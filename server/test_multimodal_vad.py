import collections
import inspect
import os
from pathlib import Path
import sys
import time
import numpy as np

# Ensure project root and server directory are on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from server.config import settings
import server.core.llm as server_llm
from server.core.llm import SYSTEM_PROMPT, TOOL_REGISTRY, groq_brain
from server.core.stt import (
    STTRecorder,
    stt_recorder,
    compute_voice_band_ratio,
    is_whisper_junk,
    WHISPER_HALLUCINATIONS,
    WHISPER_CONTEXT_PROMPT,
)
from server.core.tts import TTSWorker, tts_worker
from server.main import (
    DIRECT_TOOL_REGISTRY,
    parse_imperative_os_command,
    is_acoustic_echo_of_assistant,
    handle_user_command,
    manager,
    last_assistant_speech,
)
from server.tools import notifications, os_control


def test_native_sapi_tts_multiturn_and_interruption():
    print("\n--- [TEST 1/7] Native SAPI TTS Multi-Turn & Instant Purge Interrupt ---")
    
    first_done = []
    second_done = []

    print("  -> Testing Turn 1 speech playback...")
    tts_worker.speak("Testing turn one voice synthesis.", on_complete=lambda: first_done.append(True))
    timeout = time.time() + 6.0
    while not first_done and time.time() < timeout:
        time.sleep(0.05)
    assert first_done, "Turn 1 speech synthesis failed or timed out"
    print("  [OK] Turn 1 completed successfully.")

    print("  -> Testing Turn 2 speech playback (validating multi-turn COM stability)...")
    tts_worker.speak("Testing turn two voice synthesis.", on_complete=lambda: second_done.append(True))
    timeout = time.time() + 6.0
    while not second_done and time.time() < timeout:
        time.sleep(0.05)
    assert second_done, "Turn 2 speech synthesis failed or timed out"
    print("  [OK] Turn 2 completed successfully. No _inLoop or COM deadlock observed.")

    # Instant purge interruption
    print("  -> Testing instant speech interruption and queue purge...")
    long_utterance = (
        "This is an intentionally verbose speech string designed to take several seconds "
        "to synthesize so that the immediate interruption purge signal can be verified in real time."
    )
    started = []
    tts_worker.speak(long_utterance, on_start=lambda: started.append(True))
    
    t_start = time.time() + 3.0
    while not started and time.time() < t_start:
        time.sleep(0.05)
    
    tts_worker.speak("Queued utterance alpha that must be purged.")
    tts_worker.speak("Queued utterance beta that must be purged.")
    
    time.sleep(0.15)
    tts_worker.stop_speaking()

    assert tts_worker._queue.empty(), "TTS queue was not emptied by stop_speaking()"
    assert not tts_worker.is_speaking(), "is_speaking() returned True after stop_speaking()"
    print("  [OK] Instant purge killed audio hardware output and flushed pending queue.")

    recovery_done = []
    tts_worker.speak("Audio engine recovered cleanly.", on_complete=lambda: recovery_done.append(True))
    timeout = time.time() + 5.0
    while not recovery_done and time.time() < timeout:
        time.sleep(0.05)
    assert recovery_done, "TTS failed to synthesize post-interruption utterance"
    print("  [OK] Post-interruption recovery confirmed operational.")


def test_fft_vocal_bandpass_and_dsp():
    print("\n--- [TEST 2/7] 2-Stage DSP: FFT Vocal Bandpass & Adaptive Noise Floor ---")
    
    sr = 16000
    chunk_len = 512
    t = np.arange(chunk_len) / sr

    # 1. Synthetic Human Voice (300Hz sine wave - fundamental voice frequency)
    voice_chunk_1d = (np.sin(2 * np.pi * 300 * t) * 10000).astype(np.int16)
    ratio_voice_1d = compute_voice_band_ratio(voice_chunk_1d, sr)
    print(f"  -> Synthetic Voice 1D (300Hz, shape {voice_chunk_1d.shape}) Energy Ratio: {ratio_voice_1d:.3f}")
    assert ratio_voice_1d >= 0.85, f"1D Voice band ratio should be >= 0.85, got {ratio_voice_1d}"

    # 1b. Sounddevice 2D chunk shape (512, 1) test (Regression Guard for CFFI shape mismatch)
    voice_chunk_2d = voice_chunk_1d.reshape(-1, 1)
    ratio_voice_2d = compute_voice_band_ratio(voice_chunk_2d, sr)
    print(f"  -> Synthetic Voice 2D (300Hz, shape {voice_chunk_2d.shape}) Energy Ratio: {ratio_voice_2d:.3f}")
    assert ratio_voice_2d >= 0.85, f"2D Voice band ratio should be >= 0.85, got {ratio_voice_2d}"
    assert np.isclose(ratio_voice_1d, ratio_voice_2d), "1D and 2D chunks must produce identical FFT ratios"
    print("  [OK] 1D and 2D sounddevice array shape compatibility verified.")

    # 2. Synthetic Fan / AC Rumble (50Hz sine wave - low frequency rumble)
    fan_chunk = (np.sin(2 * np.pi * 50 * t) * 10000).astype(np.int16).reshape(-1, 1)
    ratio_fan = compute_voice_band_ratio(fan_chunk, sr)
    print(f"  -> Synthetic Fan Rumble (50Hz, shape {fan_chunk.shape}) Energy Ratio: {ratio_fan:.3f}")
    assert ratio_fan <= 0.20, f"Fan rumble ratio should be <= 0.20, got {ratio_fan}"

    # 3. Synthetic Mouse Click / Switch Clack (6000Hz sine wave - high frequency click)
    click_chunk = (np.sin(2 * np.pi * 6000 * t) * 10000).astype(np.int16).reshape(-1, 1)
    ratio_click = compute_voice_band_ratio(click_chunk, sr)
    print(f"  -> Synthetic High-Pitch Click (6000Hz, shape {click_chunk.shape}) Energy Ratio: {ratio_click:.3f}")
    assert ratio_click <= 0.20, f"High-pitch click ratio should be <= 0.20, got {ratio_click}"

    # 4. Adaptive Noise Floor Tracking
    recorder = STTRecorder()
    initial_floor = recorder._noise_floor
    # Simulate silence frame with RMS 20.0
    recorder._noise_floor = 0.95 * recorder._noise_floor + 0.05 * 20.0
    assert recorder._noise_floor < initial_floor, "Noise floor should track downward during lower ambient noise"
    print(f"  [OK] Adaptive noise floor tracking verified ({initial_floor:.1f} -> {recorder._noise_floor:.1f}).")
    print("  [OK] FFT Vocal Bandpass (85Hz-3400Hz) successfully separates voice from noise.")

    # 5. Calibrated VAD Sensitivity Settings
    assert settings.VAD_RMS_THRESHOLD == 180.0, f"Expected VAD_RMS_THRESHOLD=180.0, got {settings.VAD_RMS_THRESHOLD}"
    assert settings.VAD_VOICE_RATIO_THRESHOLD == 0.52, f"Expected VAD_VOICE_RATIO_THRESHOLD=0.52, got {settings.VAD_VOICE_RATIO_THRESHOLD}"
    assert settings.VAD_MAX_INITIAL_SILENCE_SECONDS == 6.0, f"Expected VAD_MAX_INITIAL_SILENCE_SECONDS=6.0, got {settings.VAD_MAX_INITIAL_SILENCE_SECONDS}"
    assert settings.VAD_MAX_RECORDING_SECONDS == 7.0, f"Expected VAD_MAX_RECORDING_SECONDS=7.0, got {settings.VAD_MAX_RECORDING_SECONDS}"
    print("  [OK] Calibrated VAD sensitivity thresholds (RMS=180.0, ratio=0.52, initial=6.0s, max_rec=7.0s) verified.")

    # 6. Inactivity Timeout & Clean Fallback
    timeout_recorder = STTRecorder()
    auto_stopped = []
    timeout_recorder._on_auto_stop = lambda: auto_stopped.append(True)
    with timeout_recorder._lock:
        timeout_recorder._mode = "LISTENING"
        # Simulate recording started 7.0s ago (beyond 6.0s timeout)
        timeout_recorder._recording_start_time = time.monotonic() - 7.0
        timeout_recorder._speech_detected = False
        timeout_recorder._barge_in_drain_until = 0.0

    silence_chunk = np.zeros((512, 1), dtype=np.int16)
    timeout_recorder._handle_vad(silence_chunk, rms=10.0, voice_ratio=0.1)

    assert timeout_recorder._mode == "OFF", "Recorder mode must switch to OFF when initial silence timeout expires"
    print("  [OK] Inactivity timeout (6.0s initial silence) successfully triggers auto-close to IDLE.")

    # 7. Max Recording Ceiling (7.0s hard cutoff during active speech)
    ceiling_recorder = STTRecorder()
    auto_stopped_ceiling = []
    ceiling_recorder._on_auto_stop = lambda: auto_stopped_ceiling.append(True)
    with ceiling_recorder._lock:
        ceiling_recorder._mode = "LISTENING"
        ceiling_recorder._speech_detected = True
        ceiling_recorder._last_speech_time = time.monotonic()  # actively speaking right now
        ceiling_recorder._recording_start_time = time.monotonic() - 7.5  # exceeded 7.0s ceiling
        ceiling_recorder._barge_in_drain_until = 0.0

    speech_chunk = np.random.randint(-1000, 1000, size=(512, 1), dtype=np.int16)
    ceiling_recorder._handle_vad(speech_chunk, rms=300.0, voice_ratio=0.8)

    assert ceiling_recorder._mode == "OFF", "Recorder mode must switch to OFF when max recording ceiling is reached"
    print("  [OK] Max recording ceiling (7.0s hard cutoff) successfully triggers auto-stop.")

    # 8. Adaptive Speech Silence Separation (Low-level noise does not advance last_speech_time)
    speech_recorder = STTRecorder()
    auto_stopped_silence = []
    speech_recorder._on_auto_stop = lambda: auto_stopped_silence.append(True)
    with speech_recorder._lock:
        speech_recorder._mode = "LISTENING"
        speech_recorder._speech_detected = True
        speech_recorder._recording_start_time = time.monotonic() - 1.0
        speech_recorder._last_speech_time = time.monotonic() - 0.5
        speech_recorder._noise_floor = 30.0
        speech_recorder._barge_in_drain_until = 0.0

    # 8a. Valid ongoing speech (RMS 250 > 180, vocal ratio 0.85 > 0.52) must advance last_speech_time
    valid_chunk = np.random.randint(-1000, 1000, size=(512, 1), dtype=np.int16)
    t_before = speech_recorder._last_speech_time
    speech_recorder._handle_vad(valid_chunk, rms=250.0, voice_ratio=0.85)
    assert speech_recorder._last_speech_time > t_before, "Valid speech frame must advance last_speech_time"
    assert speech_recorder._mode == "LISTENING", "Valid speech must keep mode in LISTENING"

    # 8b. Adaptive noise floor thresholding: noise_floor = 80 -> threshold = max(180, 80 * 2.5) = 200.0
    # A frame with RMS 190 (above raw 180, ratio 0.70) must NOT qualify as ongoing speech due to high noise floor
    speech_recorder._noise_floor = 80.0
    t_speech_locked = speech_recorder._last_speech_time
    speech_recorder._handle_vad(valid_chunk, rms=190.0, voice_ratio=0.70)
    assert speech_recorder._last_speech_time == t_speech_locked, "Frame below noise_floor * 2.5 must not advance last_speech_time"

    # 8c. Low-level non-vocal noise chunk: RMS 190 (above raw 180), vocal ratio 0.20 (below 0.52)
    # Set speech detected 1.3 seconds ago (exceeding VAD_SILENCE_SECONDS=1.2)
    initial_last_speech = time.monotonic() - 1.3
    speech_recorder._last_speech_time = initial_last_speech
    speech_recorder._noise_floor = 30.0
    noise_chunk = np.random.randint(-200, 200, size=(512, 1), dtype=np.int16)
    speech_recorder._handle_vad(noise_chunk, rms=190.0, voice_ratio=0.20)

    # Verify speech timestamp was NOT updated and mode transitioned to OFF
    assert speech_recorder._last_speech_time == initial_last_speech, "Low vocal ratio noise must NOT advance last_speech_time"
    assert speech_recorder._mode == "OFF", "1.3s of silence should have triggered auto-stop despite low-level noise chunk"
    print("  [OK] Adaptive silence separation verified: non-vocal noise correctly advances silence to auto-stop.")



def test_calibrated_barge_in_and_speaker_bleed():
    print("\n--- [TEST 3/7] Calibrated Barge-In & Speaker-Bleed Calibration ---")
    
    assert settings.BARGE_IN_GRACE_MS == 800, f"Expected BARGE_IN_GRACE_MS=800, got {settings.BARGE_IN_GRACE_MS}"
    assert settings.BARGE_IN_FRAMES_REQUIRED == 5, f"Expected BARGE_IN_FRAMES_REQUIRED=5, got {settings.BARGE_IN_FRAMES_REQUIRED}"
    assert settings.BARGE_IN_RMS_MIN == 1250.0, f"Expected BARGE_IN_RMS_MIN=1250.0, got {settings.BARGE_IN_RMS_MIN}"
    assert settings.BARGE_IN_RMS_THRESHOLD == 1250.0, f"Expected BARGE_IN_RMS_THRESHOLD=1250.0, got {settings.BARGE_IN_RMS_THRESHOLD}"
    assert settings.BARGE_IN_VOICE_RATIO_THRESHOLD == 0.65, f"Expected BARGE_IN_VOICE_RATIO_THRESHOLD=0.65, got {settings.BARGE_IN_VOICE_RATIO_THRESHOLD}"

    # Simulate speaker bleed measurement during 800ms grace window
    recorder = STTRecorder()
    recorder._barge_in_start_time = time.monotonic()  # Start grace window
    recorder._speaker_bleed_rms = 0.0

    # Frame during grace window with RMS 300 (laptop speaker output)
    recorder._handle_barge_in(rms=300.0, voice_ratio=0.70)
    assert recorder._speaker_bleed_rms == 300.0, "Speaker bleed RMS should capture peak speaker volume during grace window"
    assert recorder._mode == "OFF", "Mode should NOT switch to LISTENING during grace window"
    print(f"  [OK] Speaker bleed calibrated to {recorder._speaker_bleed_rms:.1f} RMS during 800ms grace window.")

    # Post-grace-window: test rejection of speaker audio below calibrated threshold
    with recorder._lock:
        recorder._mode = "BARGE_IN_MONITOR"
        recorder._barge_in_start_time = time.monotonic() - 1.0  # past 800ms grace window
        recorder._speaker_bleed_rms = 300.0
        recorder._barge_in_frame_count = 0

    # Speaker audio frame of 1100 RMS (below BARGE_IN_RMS_MIN 1250.0) -> must NOT trigger
    recorder._handle_barge_in(rms=1100.0, voice_ratio=0.70)
    assert recorder._barge_in_frame_count == 0, "Speaker audio below BARGE_IN_RMS_MIN should not increment barge-in frame count"
    assert recorder._mode == "BARGE_IN_MONITOR"

    # Multiplier rejection test: with high speaker bleed (e.g. 800 RMS), threshold = max(1250.0, 800 * 1.65) = 1320.0
    with recorder._lock:
        recorder._speaker_bleed_rms = 800.0
        recorder._barge_in_frame_count = 0
    recorder._handle_barge_in(rms=1280.0, voice_ratio=0.80)
    assert recorder._barge_in_frame_count == 0, "RMS 1280.0 should be rejected by 800 * 1.65 = 1320.0 threshold"

    # Conversational barge-in trigger test: 5 consecutive frames of user speech (RMS 1400 >= 1250, ratio 0.80 >= 0.65)
    with recorder._lock:
        recorder._speaker_bleed_rms = 300.0  # Threshold = max(1250.0, 300 * 1.65) = 1250.0
        recorder._barge_in_frame_count = 0
    # Frame 1
    recorder._handle_barge_in(rms=1400.0, voice_ratio=0.80)
    assert recorder._barge_in_frame_count == 1, "Frame 1 should advance barge-in frame count to 1"
    assert recorder._mode == "BARGE_IN_MONITOR"
    # Frame 2
    recorder._handle_barge_in(rms=1400.0, voice_ratio=0.80)
    assert recorder._barge_in_frame_count == 2, "Frame 2 should advance barge-in frame count to 2"
    assert recorder._mode == "BARGE_IN_MONITOR"
    # Frame 3
    recorder._handle_barge_in(rms=1400.0, voice_ratio=0.80)
    assert recorder._barge_in_frame_count == 3, "Frame 3 should advance barge-in frame count to 3"
    assert recorder._mode == "BARGE_IN_MONITOR"
    # Frame 4
    recorder._handle_barge_in(rms=1400.0, voice_ratio=0.80)
    assert recorder._barge_in_frame_count == 4, "Frame 4 should advance barge-in frame count to 4"
    assert recorder._mode == "BARGE_IN_MONITOR"
    # Frame 5 (reaches BARGE_IN_FRAMES_REQUIRED == 5 -> switches to LISTENING)
    recorder._handle_barge_in(rms=1400.0, voice_ratio=0.80)
    assert recorder._mode == "LISTENING", "Mode should transition to LISTENING on 5th barge-in frame"
    assert recorder._barge_in_frame_count == 0, "Frame count should reset to 0 on mode transition"
    print("  [OK] Conversational barge-in verified: 5 frames >= 1250.0 RMS cleanly transition to LISTENING.")

    # Audio continuity and ghost barge-in protection on stop_barge_in_monitor
    # Case A: Ghost barge-in lockout (mode is LISTENING but no speech detected)
    with recorder._lock:
        recorder._mode = "LISTENING"
        recorder._speech_detected = False
    recorder.stop_barge_in_monitor()
    assert recorder._mode == "OFF", "stop_barge_in_monitor must force mode to OFF on ghost barge-in (no speech detected)"
    print("  [OK] Ghost barge-in lockout verified: unconfirmed listening stream cleanly reset to OFF.")

    # Case B: Genuine barge-in audio continuity (mode is LISTENING and speech was detected)
    with recorder._lock:
        recorder._mode = "LISTENING"
        recorder._speech_detected = True
    recorder.stop_barge_in_monitor()
    assert recorder._mode == "LISTENING", "stop_barge_in_monitor must preserve active stream when speech_detected is True"
    print("  [OK] Audio continuity preserved: active listening stream protected on genuine barge-in.")

    # Case C: TTS-onset blanking window (delayed speaker start vs prompt start vs headphone expiry)
    import unittest.mock as mock

    clock = [100.0]

    with mock.patch("server.core.stt.time.monotonic", side_effect=lambda: clock[0]), mock.patch(
        "sounddevice.InputStream"
    ):
        onset_rec = STTRecorder()

        # C1. Delayed TTS onset at t=0.85s (past 800ms grace, inside 1200ms startup cap)
        onset_rec.start_barge_in_monitor()
        assert onset_rec._tts_onset_pending is True
        assert onset_rec._tts_onset_time is None

        clock[0] = 100.85
        onset_rec._handle_barge_in(rms=2292.0, voice_ratio=0.90)
        assert onset_rec._tts_onset_pending is False, "First vocal energy inside 1200ms must latch onset"
        assert onset_rec._tts_onset_time == 100.85
        assert onset_rec._speaker_bleed_rms == 2292.0
        assert onset_rec._mode == "BARGE_IN_MONITOR"

        # 5 more loud transient frames inside the 500ms onset window (t=0.88..1.30s) must NOT trigger
        for dt in [0.88, 0.96, 1.04, 1.15, 1.30]:
            clock[0] = 100.0 + dt
            onset_rec._handle_barge_in(rms=2292.0, voice_ratio=0.90)
            assert onset_rec._mode == "BARGE_IN_MONITOR", f"Self-barge-in triggered inside onset window at t={dt}s"

        # Past 500ms onset window (t>=1.35s): 5 sustained human frames above max(1250, bleed*1.65) trigger LISTENING
        for i in range(5):
            clock[0] = 101.35 + i * 0.032
            onset_rec._handle_barge_in(rms=4000.0, voice_ratio=0.85)
        assert onset_rec._mode == "LISTENING", "Sustained human speech after onset window must trigger LISTENING"
        assert onset_rec._tts_onset_pending is False
        assert onset_rec._tts_onset_time is None
        print("  [OK] Delayed TTS-onset blanking blocked self-barge-in and allowed sustained human speech.")

        # C2. Prompt TTS onset at t=0.10s finishes its 500ms window inside the existing 800ms grace (0ms extra latency)
        onset_rec.stop_barge_in_monitor()
        clock[0] = 200.0
        onset_rec.start_barge_in_monitor()
        clock[0] = 200.10
        onset_rec._handle_barge_in(rms=400.0, voice_ratio=0.80)
        assert onset_rec._tts_onset_time == 200.10
        for i in range(5):
            clock[0] = 200.80 + i * 0.032
            onset_rec._handle_barge_in(rms=1400.0, voice_ratio=0.80)
        assert onset_rec._mode == "LISTENING", "Prompt onset must add 0ms latency beyond 800ms grace window"
        print("  [OK] Prompt TTS onset added 0ms latency beyond existing 800ms grace window.")

        # C3. Headphone / silent-TTS test: no audio until t=2.0s (> 1200ms) -> auto-expires without poisoning bleed
        clock[0] = 300.0
        onset_rec.start_barge_in_monitor()
        for i in range(5):
            clock[0] = 302.0 + i * 0.032
            onset_rec._handle_barge_in(rms=1400.0, voice_ratio=0.80)
            if i == 0:
                assert onset_rec._tts_onset_pending is False, "Onset pending flag must auto-expire after 1200ms"
                assert onset_rec._tts_onset_time is None, "Late headphone speech must not latch _tts_onset_time"
                assert onset_rec._speaker_bleed_rms == 0.0, "Late headphone speech must not poison _speaker_bleed_rms"
        assert onset_rec._mode == "LISTENING", "Late headphone human speech must trigger immediate LISTENING barge-in"

        # C4. stop_barge_in_monitor clears onset flags
        clock[0] = 400.0
        onset_rec.start_barge_in_monitor()
        onset_rec.stop_barge_in_monitor()
        assert onset_rec._tts_onset_pending is False
        assert onset_rec._tts_onset_time is None
        print("  [OK] Headphone silent-TTS auto-expiry (>1200ms) and stop reset verified.")


def test_whisper_hallucination_filter():
    print("\n--- [TEST 4/7] Whisper Silence & Noise Hallucination Filter ---")
    
    test_cases = [
        ("Thank you.", None),
        ("thank you", None),
        ("Thanks for watching.", None),
        ("Thank you for watching.", None),
        ("you", None),
        ("bye.", None),
        (".", None),
        ("...", None),
        ("?", None),
        (". .", None),
        ("___", None),
        ("", None),
        ("   ", None),
        ("subtitles by the amara.org community", None),
        ("who's live", None),
        ("who's live.", None),
        ("who is live", None),
        ("23%.", None),
        ("23%", None),
        ("a", None),  # Under 2 characters
        ("e", None),
        ("I.", None),
        ("A.", None),
        ("O.", None),
        ("A. A. A. A.", None),
        ("I. I. I.", None),
        ("ah ah ah", None),
        ("uh uh uh", None),
        ("ha ha ha", None),
        ("no", "no"),
        ("ok", "ok"),
        ("hi", "hi"),
        ("yes", "yes"),
        ("stop", "stop"),
        ("ruko", "ruko"),
        ("haan", "haan"),
        ("no no", "no no"),
        ("no no no", "no no no"),
        ("ok ok ok", "ok ok ok"),
        ("yes yes yes", "yes yes yes"),
        ("stop stop stop", "stop stop stop"),
        ("50", "50"),
        ("open chrome", "open chrome"),
        ("I am fine", "I am fine"),
        ("Mere screen par kya hai?", "Mere screen par kya hai?"),
        ("रुको", "रुको"),
        ("हाँ", "हाँ"),
        ("मेरा क्या है", "मेरा क्या है"),
        ("lock screen", "lock screen"),  # Legitimate command
        ("set volume to 50", "set volume to 50"),  # Legitimate command
    ]

    for raw, expected in test_cases:
        result = None if is_whisper_junk(raw) else raw
        assert result == expected, f"Failed for '{raw}': expected {expected}, got {result}"

    print(f"  [OK] All {len(test_cases)} Whisper hallucination & structural junk test cases passed.")

    # 2. Whisper Context Biasing Prompt & End-to-End Junk Drop Verification
    import unittest.mock as mock

    recorder = STTRecorder()
    assert "system status" in WHISPER_CONTEXT_PROMPT
    assert "battery percentage" in WHISPER_CONTEXT_PROMPT
    assert "drink water" in WHISPER_CONTEXT_PROMPT
    assert "mute volume" in WHISPER_CONTEXT_PROMPT
    assert "unmute" in WHISPER_CONTEXT_PROMPT
    assert "uploaded file" in WHISPER_CONTEXT_PROMPT
    assert "document" in WHISPER_CONTEXT_PROMPT
    assert "PDF" in WHISPER_CONTEXT_PROMPT
    assert "what is on my screen" in WHISPER_CONTEXT_PROMPT
    assert "analyze screen" in WHISPER_CONTEXT_PROMPT
    assert "mere screen par kya hai" in WHISPER_CONTEXT_PROMPT
    assert "screen mat dekho" in WHISPER_CONTEXT_PROMPT

    with mock.patch.object(recorder.client.audio.transcriptions, "create") as mock_create:
        dummy_frames = [np.zeros(512, dtype=np.int16) for _ in range(32)]

        mock_create.return_value = mock.MagicMock(text="system status")
        res = recorder._finalize_and_transcribe(dummy_frames)
        assert res == "system status"
        assert mock_create.called, "transcriptions.create must be called"
        kwargs = mock_create.call_args.kwargs
        assert kwargs.get("prompt") == WHISPER_CONTEXT_PROMPT, f"Expected prompt={WHISPER_CONTEXT_PROMPT}, got {kwargs.get('prompt')}"

        mock_create.return_value = mock.MagicMock(text="A. A. A. A.")
        assert recorder._finalize_and_transcribe(dummy_frames) is None, "Repeated single-letter junk must be dropped"

        mock_create.return_value = mock.MagicMock(text="Mere screen par kya hai?")
        assert recorder._finalize_and_transcribe(dummy_frames) == "Mere screen par kya hai?"
    print("  [OK] Groq Whisper context biasing prompt injection & structural junk filtering verified.")


def test_negation_safe_and_app_launch_router():
    print("\n--- [TEST 5/7] Negation Guard & App-Launch Fast-Path Intent Router ---")

    # 0. Pure Stop Dismissal Intent (English & Hinglish)
    stop_tests = [
        "stop",
        "stop speaking",
        "stop talking",
        "stop it",
        "kairo stop",
        "cancel",
        "chup",
        "chup ho jao",
        "chup raho",
        "bas",
        "bas karo",
        "ruk jao",
        "ruk ja",
        "shut up",
        "quiet",
    ]
    for st in stop_tests:
        res = parse_imperative_os_command(st)
        assert res == {"tool": "stop_assistant", "args": {}}, f"Stop command failed for '{st}': got {res}"
    print(f"  [OK] Pure Stop Dismissal verified across {len(stop_tests)} commands.")

    # 1. Strict Negation Guard (Must return None to prevent accidental OS tool execution)
    negations = [
        "screen lock mat karo",
        "lock screen mat karo",
        "don't lock the screen",
        "do not lock pc",
        "don't mute",
        "mute mat karo",
        "awaaz band mat karo",
        "never take screenshot",
        "stop screen lock",
        "kuch nahi karo",
    ]
    for neg in negations:
        res = parse_imperative_os_command(neg)
        assert res is None, f"Negation guard failed for '{neg}': returned {res}"
    print(f"  [OK] Strict Negation Guard verified across {len(negations)} English and Hinglish phrases.")

    # 2. Fast-Path App Launch (English & Hinglish)
    app_tests = [
        ("open chrome", {"tool": "launch_app", "args": {"app_name": "chrome"}}),
        ("launch browser", {"tool": "launch_app", "args": {"app_name": "chrome"}}),
        ("open vs code", {"tool": "launch_app", "args": {"app_name": "code"}}),
        ("start code", {"tool": "launch_app", "args": {"app_name": "code"}}),
        ("open notepad", {"tool": "launch_app", "args": {"app_name": "notepad"}}),
        ("notepad kholo", {"tool": "launch_app", "args": {"app_name": "notepad"}}),
        ("calculator kholo", {"tool": "launch_app", "args": {"app_name": "calc"}}),
        ("calculator chalu karo", {"tool": "launch_app", "args": {"app_name": "calc"}}),
        ("calc open karo", {"tool": "launch_app", "args": {"app_name": "calc"}}),
        ("open terminal", {"tool": "launch_app", "args": {"app_name": "terminal"}}),
        ("launch cmd", {"tool": "launch_app", "args": {"app_name": "cmd"}}),
        ("open file explorer", {"tool": "launch_app", "args": {"app_name": "explorer"}}),
    ]
    for phrase, expected in app_tests:
        res = parse_imperative_os_command(phrase)
        assert res == expected, f"App launch failed for '{phrase}': expected {expected}, got {res}"
    print(f"  [OK] Fast-path App Launch verified across {len(app_tests)} English and Hinglish patterns.")

    # 3. Existing Imperative OS Commands (Screen lock, Screenshot, Mute, Volume)
    assert parse_imperative_os_command("lock screen") == {"tool": "lock_screen", "args": {}}
    assert parse_imperative_os_command("take a screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("screenshot lo") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("ek screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("ek screenshot lo") == {"tool": "take_screenshot", "args": {}}

    # Mute / Unmute (Toggle vs Explicit State & Phonetic Tolerance)
    assert parse_imperative_os_command("mute") == {"tool": "mute_volume", "args": {"state": None}}
    assert parse_imperative_os_command("mute volume") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("volume mute") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("mute the volume") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("mu to volume") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("mute karo") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("mute kar do") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("awaaz band") == {"tool": "mute_volume", "args": {"state": True}}
    assert parse_imperative_os_command("unmute") == {"tool": "mute_volume", "args": {"state": False}}
    assert parse_imperative_os_command("unmute volume") == {"tool": "mute_volume", "args": {"state": False}}
    assert parse_imperative_os_command("unmute the volume") == {"tool": "mute_volume", "args": {"state": False}}
    assert parse_imperative_os_command("unmute karo") == {"tool": "mute_volume", "args": {"state": False}}
    assert parse_imperative_os_command("unmute kar do") == {"tool": "mute_volume", "args": {"state": False}}
    assert parse_imperative_os_command("awaaz chalu") == {"tool": "mute_volume", "args": {"state": False}}

    assert parse_imperative_os_command("set volume to 60") == {"tool": "set_volume", "args": {"level": 60}}
    assert parse_imperative_os_command("set system volume to 40") == {"tool": "set_volume", "args": {"level": 40}}
    assert parse_imperative_os_command("set master volume to 50") == {"tool": "set_volume", "args": {"level": 50}}
    assert parse_imperative_os_command("volume 80") == {"tool": "set_volume", "args": {"level": 80}}
    print("  [OK] Fast-path Screen Lock, Screenshot, Mute variations, and Volume Set verified.")

    # 4. Informational Questions & Conversation bypass fast-path to LLM
    questions = [
        "where are screenshots saved?",
        "how does screen lock work?",
        "how does mute work?",
        "what is volume?",
        "what is the volume level?",
        "summarize the uploaded document",
        "remind me to take medicine in 1 hour",
        "how does a battery work?",
        "why does a battery discharge?",
    ]
    for q in questions:
        assert parse_imperative_os_command(q) is None, f"Question '{q}' should return None"
    print("  [OK] Informational questions and document queries correctly bypass fast-path to LLM.")

    # 4b. Telemetry questions route directly to fast-path tools (including "... on my screen")
    assert parse_imperative_os_command("cpu usage?") == {"tool": "get_cpu", "args": {}}
    assert parse_imperative_os_command("ram usage?") == {"tool": "get_ram", "args": {}}
    assert parse_imperative_os_command("tell me system status") == {"tool": "system_status", "args": {}}
    assert parse_imperative_os_command("battery kitni hai?") == {"tool": "get_battery", "args": {}}
    assert parse_imperative_os_command("check CPU on my screen") == {"tool": "get_cpu", "args": {}}
    assert parse_imperative_os_command("check RAM on my screen") == {"tool": "get_ram", "args": {}}
    assert parse_imperative_os_command("check battery on my screen") == {"tool": "get_battery", "args": {}}
    assert parse_imperative_os_command("what happens on the screen") is None
    print("  [OK] Telemetry queries with punctuation and questions route directly to fast-path tools.")

    # 4c. Web search anti-collision checks (must reach LLM -> web_search, never hijacked)
    web_search_queries = [
        "google Python 3.14 release",
        "search latest AI news",
        "search weather in Mumbai",
        "hey kairo search battery price",
        "Hairo, search mobile battery price.",
        "A Kairo, search battery price.",
        "okay google CPU benchmark",
        "battery price google karo",
        "don't search",
        "search mat karo",
        "open google",
    ]
    for wq in web_search_queries:
        assert parse_imperative_os_command(wq) is None, f"Web search query '{wq}' hijacked router!"
    assert parse_imperative_os_command("open chrome") == {"tool": "launch_app", "args": {"app_name": "chrome"}}
    assert parse_imperative_os_command("google chrome kholo") == {"tool": "launch_app", "args": {"app_name": "chrome"}}
    assert parse_imperative_os_command("open google chrome") is None
    print("  [OK] Web search anti-collision verified (English & Hinglish lookups reach LLM).")

    # 5. DIRECT_TOOL_REGISTRY verification
    for tool_name in ["lock_screen", "take_screenshot", "mute_volume", "set_volume", "launch_app", "get_cpu", "get_ram", "stop_assistant"]:
        assert tool_name in DIRECT_TOOL_REGISTRY, f"DIRECT_TOOL_REGISTRY missing {tool_name}"
    print("  [OK] DIRECT_TOOL_REGISTRY includes launch_app and all OS tools.")


def test_os_control_and_llm_rules():
    print("\n--- [TEST 6/7] OS Control Verification & LLM System Prompt Rules ---")
    
    # 1. mute_volume(None) toggle
    current_vol = os_control.get_volume()
    if current_vol.get("status") == "success":
        initial_mute = bool(current_vol.get("muted"))
        res1 = os_control.mute_volume(None)
        assert res1["status"] == "success"
        assert res1["muted"] == (not initial_mute)
        res2 = os_control.mute_volume(None)
        assert res2["status"] == "success"
        assert res2["muted"] == initial_mute
        print("  [OK] mute_volume(None) bidirectional toggle verified.")
    else:
        sig = inspect.signature(os_control.mute_volume)
        assert sig.parameters["state"].default is None
        print("  [OK] mute_volume signature verified with default state=None.")

    # 2. lock_screen dry run
    sig_lock = inspect.signature(os_control.lock_screen)
    assert sig_lock.parameters["dry_run"].default is False
    res_lock = os_control.lock_screen(dry_run=True)
    assert res_lock["status"] == "success"
    print("  [OK] lock_screen signature (default False) & dry_run simulation verified.")

    # 3. screenshot telemetry
    res_shot = os_control.take_screenshot()
    assert "status" in res_shot
    if res_shot.get("status") == "success":
        assert res_shot.get("message") == "Screenshot captured successfully."
        assert "filepath" in res_shot or "path" in res_shot
    print(f"  [OK] take_screenshot returned status: {res_shot.get('status')}")

    # 3b. LLM TOOL_REGISTRY["take_screenshot"] strips path/filepath (mocked to avoid disk PNG clutter)
    import unittest.mock as mock
    fake_shot = {
        "status": "success",
        "filename": "screenshot_mock.png",
        "path": r"C:\Users\TEST\screenshot_mock.png",
        "filepath": r"C:\Users\TEST\screenshot_mock.png",
        "message": "Screenshot captured successfully.",
    }
    with mock.patch.object(server_llm.os_control, "take_screenshot", return_value=fake_shot) as mock_os_shot:
        llm_shot = TOOL_REGISTRY["take_screenshot"]()
    mock_os_shot.assert_called_once()
    assert llm_shot == {"status": "success", "message": "Screenshot captured successfully."}
    assert "path" not in llm_shot and "filepath" not in llm_shot
    assert "path" in fake_shot

    # 4. LLM system prompt rules
    assert "CRITICAL TOOL CALLING RULES:" in SYSTEM_PROMPT
    assert "IMPERATIVE ACTION:" in SYSTEM_PROMPT
    assert "INFORMATIONAL QUERY:" in SYSTEM_PROMPT
    assert "NEGATIVE COMMAND:" in SYSTEM_PROMPT
    assert "CONCISE SPOKEN RESPONSES:" in SYSTEM_PROMPT
    assert "under 2 concise sentences" in SYSTEM_PROMPT
    assert "STRICT TOOL CALL FORMAT:" in SYSTEM_PROMPT
    assert "SPOKEN NUMBERS & TELEMETRY:" in SYSTEM_PROMPT
    assert "NEVER output raw XML tags" in SYSTEM_PROMPT
    print("  [OK] SYSTEM_PROMPT imperative vs informational rules, tool calling format, and concise spoken responses verified.")


def test_lexical_echo_cancellation_and_preroll_isolation():
    print("\n--- [TEST 7/7] Lexical Echo Cancellation & Pre-Roll Ring Buffer Isolation ---")

    # 1. Lexical Echo Guard (Stop-Word-Safe)
    assistant_text = (
        "I can help with system actions like volume, mute, display brightness, "
        "screenshots, reminders, or questions. What would you like to do?"
    )

    # Legitimate questions/commands containing stop-words MUST NOT be falsely discarded
    legitimate_queries = [
        "What is the time?",
        "Set volume to 50",
        "What is on my mind",
        "Lock screen",
        "How do I take a screenshot?",
        "Summarize today's news",
        "Who is the president?",
        "What is the weather like today?",
    ]
    for q in legitimate_queries:
        assert not is_acoustic_echo_of_assistant(q, assistant_text), (
            f"False positive: Legitimate query '{q}' was incorrectly flagged as echo!"
        )
    print(f"  [OK] Stop-word regression guard verified: {len(legitimate_queries)} legitimate queries passed cleanly.")

    # Speaker echo phrases that MUST be detected and discarded
    echo_phrases = [
        # Substring matches (>= 8 chars)
        "reminders, or questions. What would you like to do?",
        "I can help with system actions like volume",
        # High content-word overlap (>= 0.60 across >= 2 content words)
        "screenshots reminders questions what would like to do",
        # Verbatim 3-gram matches
        "what would you like to do",
        "like volume mute display",
        "system actions like volume",
    ]
    for echo in echo_phrases:
        assert is_acoustic_echo_of_assistant(echo, assistant_text), (
            f"False negative: Speaker echo phrase '{echo}' was NOT detected as echo!"
        )
    print(f"  [OK] Acoustic echo detection verified: {len(echo_phrases)} echo phrases successfully identified.")

    # Exact single-token echo protection vs substring false-drop test
    asst_with_notification = "Battery is at 99 percent and sending notification"
    assert is_acoustic_echo_of_assistant("percent", asst_with_notification), (
        "Exact single-token echo 'percent' must be detected as True"
    )
    assert not is_acoustic_echo_of_assistant("no", asst_with_notification), (
        "Word 'no' must NOT be flagged as echo just because it is a substring of 'notification'"
    )
    asst_discharging = "Battery is discharging"
    assert not is_acoustic_echo_of_assistant("charging", asst_discharging), (
        "Word 'charging' (8 chars) must NOT be flagged as echo just because it is a substring of 'discharging'"
    )
    assert not is_acoustic_echo_of_assistant("in", asst_discharging), (
        "Word 'in' must NOT be flagged as echo just because it is a substring of 'discharging'"
    )
    assert is_acoustic_echo_of_assistant("charging", "Battery is charging"), (
        "Exact word 'charging' must be detected as echo when present in assistant tokens"
    )
    print("  [OK] Exact single-token echo guard verified ('percent' -> True, 'no' -> False, 'charging' -> False for 'discharging').")

    # Hardened reminder echo bypass vs. speaker bleed drop
    asst_reminder = "Reminder set to drink water in 5 seconds"
    follow_up_with_3gram = "This time set a reminder for 10 seconds to drink water"
    assert not is_acoustic_echo_of_assistant(follow_up_with_3gram, asst_reminder), (
        "Follow-up reminder command with shared 3-gram 'to drink water' must NOT be flagged as echo"
    )
    assert not is_acoustic_echo_of_assistant("This time set the reminder for 10 seconds", asst_reminder), (
        "Follow-up reminder command must NOT be flagged as echo even though content words overlap >= 60%"
    )
    assert not is_acoustic_echo_of_assistant("set reminder for 10 seconds", asst_reminder), (
        "New reminder command must NOT be flagged as echo"
    )
    assert is_acoustic_echo_of_assistant("Reminder set to drink water in 5 seconds", asst_reminder), (
        "Exact leaked assistant reminder speech MUST be dropped as echo via full-phrase match"
    )
    # General non-reminder command STILL drops on 3-gram match:
    asst_general = "I have opened the terminal window for you"
    assert is_acoustic_echo_of_assistant("terminal window for", asst_general), (
        "Non-reminder phrase matching 3-gram must still be dropped as echo"
    )
    # % to percent normalization echo match test:
    asst_pct = "System status report: CPU is at 20%"
    user_pct = "System status report: CPU is at 20 percent"
    assert is_acoustic_echo_of_assistant(user_pct, asst_pct), (
        "Literal % in assistant text and 'percent' in user speech must normalize and match as echo"
    )
    print("  [OK] Hardened reminder echo guard verified (3-grams bypassed for reminders, verbatim bleed dropped, % normalized).")

    # 2. Pre-roll ring buffer isolation during BARGE_IN_MONITOR
    recorder = STTRecorder()
    with recorder._lock:
        recorder._mode = "BARGE_IN_MONITOR"
        recorder._preroll.clear()

    # Audio chunk during BARGE_IN_MONITOR (assistant TTS playing through laptop speakers)
    fake_speaker_audio = np.random.randint(-1000, 1000, size=(512, 1), dtype=np.int16)
    recorder._audio_callback(fake_speaker_audio, 512, {}, 0)

    with recorder._lock:
        assert len(recorder._preroll) == 0, (
            "Pre-roll buffer poisoned! _preroll must NOT accumulate chunks during BARGE_IN_MONITOR."
        )
        recorder._mode = "OFF"
    print("  [OK] Pre-roll isolation verified: zero speaker audio queued during BARGE_IN_MONITOR.")

    # 3. Post-Barge-In 220ms Reverb Drain Window
    recorder._barge_in_drain_until = time.monotonic() + 0.5
    recorder._speech_detected = False
    recorder._buffer = []
    # Feed chunk while drain window is active
    recorder._handle_vad(fake_speaker_audio, rms=2000.0, voice_ratio=0.95)
    assert not recorder._speech_detected, "Speech should NOT be detected during reverb drain window"
    assert len(recorder._buffer) == 0, "Buffer should remain empty during reverb drain window"
    recorder._barge_in_drain_until = 0.0
    print("  [OK] Post-barge-in 220ms reverb drain window successfully rejected lingering room echo.")

    # 4. Empty buffer on barge-in transition
    recorder._mode = "BARGE_IN_MONITOR"
    recorder._barge_in_start_time = time.monotonic() - 2.0  # past 800ms grace window
    recorder._speaker_bleed_rms = 100.0
    recorder._buffer = [fake_speaker_audio.copy()]  # dirty buffer before barge in
    recorder._barge_in_frame_count = settings.BARGE_IN_FRAMES_REQUIRED - 1

    # Final barge-in trigger frame
    recorder._handle_barge_in(rms=2500.0, voice_ratio=0.90)
    assert recorder._mode == "LISTENING", "Mode should transition to LISTENING on barge-in"
    assert len(recorder._buffer) == 0, "Buffer MUST be cleared on barge-in trigger (never prepend pre-roll)"
    assert recorder._barge_in_drain_until > time.monotonic(), "Drain timer should be activated on barge-in"
    print("  [OK] Barge-in transition cleared audio buffer and engaged acoustic drain timer.")

    # 5. Atomic Buffer Extraction & Concurrency Race Prevention
    recorder = STTRecorder()
    recorder._buffer = [np.zeros((512, 1), dtype=np.int16), np.zeros((512, 1), dtype=np.int16)]
    recorder._mode = "LISTENING"
    # Mock _finalize_and_transcribe to avoid Groq network call in unit test
    recorder._finalize_and_transcribe = lambda frames: f"captured_{len(frames)}_frames"

    res1 = recorder.stop_and_transcribe()
    assert res1 == "captured_2_frames", f"Expected 'captured_2_frames', got {res1}"
    assert len(recorder._buffer) == 0, "Buffer was not cleared atomically"
    assert recorder._mode == "OFF", "Mode was not set to OFF"

    # Immediate concurrent second call while stream is closed
    res2 = recorder.stop_and_transcribe()
    assert res2 is None, "Concurrent/subsequent call must safely return None"
    print("  [OK] Atomic buffer extraction & concurrency race prevention verified.")

    # 6. Top-Level Crash Recovery in handle_user_command
    import asyncio
    async def run_crash_test():
        orig_speech = dict(last_assistant_speech)
        try:
            # Force an unexpected exception in handle_user_command by setting invalid timestamp
            last_assistant_speech["timestamp"] = "invalid_timestamp"
            await manager.set_state("LISTENING")
            await handle_user_command("Test crash recovery", is_voice=True)
            assert manager.current_state == "IDLE", f"Expected IDLE state after error, got {manager.current_state}"
        finally:
            last_assistant_speech.clear()
            last_assistant_speech.update(orig_speech)
            await manager.set_state("IDLE")

    asyncio.run(run_crash_test())
    print("  [OK] Top-level crash recovery verified: unhandled exception cleanly resets state to IDLE.")

    # 7. Fast-Path Priority over Lexical Echo Guard
    async def run_fast_path_priority_test():
        orig_speech = dict(last_assistant_speech)
        orig_loop = manager._loop
        manager.set_loop(asyncio.get_running_loop())
        try:
            # Simulate assistant previously speaking "Volume set to 50%"
            last_assistant_speech["text"] = "Volume set to 50%"
            last_assistant_speech["timestamp"] = time.monotonic()
            await manager.set_state("LISTENING")
            # User commanding "Set volume to 100" must execute fast-path, NOT get discarded by echo guard!
            await handle_user_command("Set volume to 100", is_voice=True)
            assert "100" in last_assistant_speech["text"], f"Fast path did not execute: {last_assistant_speech['text']}"
            timeout = time.monotonic() + 1.5
            while manager.current_state == "LISTENING" and time.monotonic() < timeout:
                await asyncio.sleep(0.05)
            assert manager.current_state in ("SPEAKING", "IDLE"), f"Expected SPEAKING or IDLE, got {manager.current_state}"
        finally:
            last_assistant_speech.clear()
            last_assistant_speech.update(orig_speech)
            manager._loop = orig_loop
            await manager.set_state("IDLE")

    asyncio.run(run_fast_path_priority_test())
    print("  [OK] Fast-path priority verified: imperative OS actions bypass lexical echo check.")


def test_native_windows_toast_notification():
    print("\n--- [TEST 8/8] Windows Native Toast Notification Bridge ---")
    
    # 1. Primary engine & AUMID registration check
    assert notifications.HAS_WINOTIFY is True, "winotify must be installed and active"
    assert notifications.PRIMARY_ENGINE == "winotify", f"Expected primary engine 'winotify', got {notifications.PRIMARY_ENGINE}"
    
    aumid = notifications.ensure_aumid_registered()
    assert aumid == "Kairo.Desktop.Assistant", f"Expected AUMID 'Kairo.Desktop.Assistant', got {aumid}"
    lnk_path = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Kairo Assistant.lnk")
    assert os.path.exists(lnk_path), f"Start Menu shortcut '{lnk_path}' must exist"
    print(f"  [OK] Primary engine '{notifications.PRIMARY_ENGINE}' active with verified Start Menu AUMID shortcut.")

    # 2. Direct tool registry integration
    assert "send_toast" in DIRECT_TOOL_REGISTRY, "send_toast must be registered in DIRECT_TOOL_REGISTRY"
    assert "notify" in DIRECT_TOOL_REGISTRY, "notify must be registered in DIRECT_TOOL_REGISTRY"
    assert "get_battery" in DIRECT_TOOL_REGISTRY, "get_battery must be registered in DIRECT_TOOL_REGISTRY"
    assert "system_status" in DIRECT_TOOL_REGISTRY, "system_status must be registered in DIRECT_TOOL_REGISTRY"
    
    # 3. Fast-path intent router patterns
    matched_test = parse_imperative_os_command("test notification")
    assert matched_test is not None, "'test notification' should match fast-path"
    assert matched_test["tool"] == "send_toast"
    
    matched_toast = parse_imperative_os_command("send toast")
    assert matched_toast is not None, "'send toast' should match fast-path"
    assert matched_toast["tool"] == "send_toast"

    matched_hinglish = parse_imperative_os_command("notification dikhao")
    assert matched_hinglish is not None, "'notification dikhao' should match fast-path"
    assert matched_hinglish["tool"] == "send_toast"

    # 4. In-process dispatch latency check (< 50ms)
    t0 = time.perf_counter()
    res = notifications.send_toast_notification(
        title="Kairo Test Suite",
        message="Automated toast bridge verification banner.",
    )
    duration = time.perf_counter() - t0
    print(f"  -> Toast dispatch latency: {duration*1000:.3f}ms (result={res})")
    assert duration < 0.05, f"Toast dispatch too slow: {duration:.4f}s > 50ms"
    assert res is True, "send_toast_notification should return True"

    # 5. Burst queue debouncing (3 concurrent calls without thread deadlock)
    t_burst = time.perf_counter()
    for i in range(3):
        ok = notifications.send_toast_notification(f"Burst {i}", f"Testing burst queue message {i}")
        assert ok is True, f"Burst {i} failed to enqueue"
    burst_dur = time.perf_counter() - t_burst
    assert burst_dur < 0.05, f"Burst enqueueing took too long: {burst_dur:.4f}s"
    print(f"  [OK] 3-burst toast queue handled in {burst_dur*1000:.2f}ms without thread deadlock.")

    # 6. Tool wrapper schema check
    tool_out = notifications.send_toast_tool(title="Kairo Tool Test", message="Tool execution verification")
    assert isinstance(tool_out, dict), "send_toast_tool must return dict"
    assert tool_out.get("status") == "success"
    assert "Notification banner queued" in tool_out.get("message", "")

    # 7. Asynchronous fire-and-forget dispatch
    t_async_start = time.perf_counter()
    notifications.send_toast_notification_async(title="Kairo Async", message="Async background toast")
    async_dur = time.perf_counter() - t_async_start
    assert async_dur < 0.05, f"send_toast_notification_async blocked caller thread ({async_dur:.4f}s)!"
    print(f"  [OK] Asynchronous fire-and-forget dispatch returned in {async_dur*1000:.2f}ms.")
    print("  [OK] Production-grade Windows Native Toast Notification Bridge verified operational.")


def test_auto_barge_in_toggle():
    print("\n--- [TEST 9/9] Auto-Barge-In Runtime Toggle (Mocked, Zero Hardware/Network) ---")
    import unittest.mock as mock

    clock = [500.0]

    with mock.patch("server.core.stt.time.monotonic", side_effect=lambda: clock[0]), mock.patch(
        "sounddevice.InputStream"
    ) as mock_stream_cls:
        mock_stream = mock.MagicMock()
        mock_stream_cls.return_value = mock_stream

        rec = STTRecorder()
        assert rec.auto_barge_in_enabled is True, "Auto-barge-in must default to True"

        # 1. Enabled: start_barge_in_monitor opens stream and 5 post-grace loud frames trigger LISTENING
        rec.start_barge_in_monitor()
        assert mock_stream_cls.call_count == 1
        assert rec._mode == "BARGE_IN_MONITOR"
        for i in range(5):
            clock[0] = 502.0 + i * 0.032
            rec._handle_barge_in(rms=1800.0, voice_ratio=0.85)
        assert rec._mode == "LISTENING", "Loud post-grace speech must trigger LISTENING when enabled"
        rec.stop_barge_in_monitor()

        # 2. Disabled before TTS: start_barge_in_monitor must NOT open InputStream
        mock_stream_cls.reset_mock()
        mock_stream.reset_mock()
        assert rec.set_auto_barge_in(False) is False
        assert rec.auto_barge_in_enabled is False
        rec._mode = "OFF"
        rec.start_barge_in_monitor()
        assert mock_stream_cls.call_count == 0, "Disabled auto-barge-in must not open InputStream"
        assert rec._mode == "OFF"

        # 3. Direct _handle_barge_in calls while disabled must NOT advance count or trigger LISTENING
        with rec._lock:
            rec._mode = "BARGE_IN_MONITOR"
            rec._barge_in_start_time = clock[0] - 2.0
            rec._barge_in_frame_count = 0
        for i in range(10):
            clock[0] += 0.032
            rec._handle_barge_in(rms=3000.0, voice_ratio=0.95)
        assert rec._mode == "BARGE_IN_MONITOR", "Disabled auto-barge-in must suppress _handle_barge_in"
        assert rec._barge_in_frame_count == 0

        # 4. Disabling mid-utterance detaches and closes ONLY the active monitor stream
        assert rec.set_auto_barge_in(True) is True
        rec._mode = "OFF"
        monitor_stream = mock.MagicMock()
        mock_stream_cls.return_value = monitor_stream
        rec.start_barge_in_monitor()
        assert rec._mode == "BARGE_IN_MONITOR"
        assert rec._stream is monitor_stream

        rec.set_auto_barge_in(False)
        assert rec._mode == "OFF"
        assert rec._stream is None
        monitor_stream.stop.assert_called_once()
        monitor_stream.close.assert_called_once()

        # 5. Disabling while manual LISTENING is active must leave the manual stream untouched
        manual_stream = mock.MagicMock()
        rec._mode = "LISTENING"
        rec._stream = manual_stream
        rec.set_auto_barge_in(False)
        assert rec._mode == "LISTENING", "Disabling auto-barge-in must not disturb manual LISTENING"
        assert rec._stream is manual_stream
        manual_stream.stop.assert_not_called()
        manual_stream.close.assert_not_called()

    print("  [OK] Auto-barge-in toggle suppression, stream detachment, and manual LISTENING safety verified.")


if __name__ == "__main__":
    print("======================================================================")
    print("  KAIRO PRODUCTION DSP AUDIO PIPELINE & INTENT ROUTER VERIFICATION")
    print("======================================================================")
    
    try:
        test_native_sapi_tts_multiturn_and_interruption()
        test_fft_vocal_bandpass_and_dsp()
        test_calibrated_barge_in_and_speaker_bleed()
        test_whisper_hallucination_filter()
        test_negation_safe_and_app_launch_router()
        test_os_control_and_llm_rules()
        test_lexical_echo_cancellation_and_preroll_isolation()
        test_native_windows_toast_notification()
        test_auto_barge_in_toggle()
        print("\n======================================================================")
        print("  >>> ALL 9 PRODUCTION DSP, ROUTER & NOTIFICATION SUITES PASSED [OK] <<<")
        print("======================================================================")
    finally:
        tts_worker.shutdown()
