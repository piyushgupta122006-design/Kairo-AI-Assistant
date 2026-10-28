import collections
import inspect
import os
from pathlib import Path
import sys
import time

# Ensure project root and server directory are on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from server.config import settings
from server.core.llm import SYSTEM_PROMPT, TOOL_REGISTRY, groq_brain
from server.core.stt import STTRecorder, stt_recorder
from server.core.tts import TTSWorker, tts_worker
from server.main import DIRECT_TOOL_REGISTRY, parse_imperative_os_command
from server.tools import os_control


def test_native_sapi_tts_multiturn_and_interruption():
    print("\n--- [TEST 1/5] Native SAPI TTS Multi-Turn & Instant Purge Interrupt ---")
    
    # 1. Multi-turn playback: Two consecutive utterances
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

    # 2. Instant purge interruption
    print("  -> Testing instant speech interruption and queue purge...")
    long_utterance = (
        "This is an intentionally verbose speech string designed to take several seconds "
        "to synthesize so that the immediate interruption purge signal can be verified in real time."
    )
    started = []
    tts_worker.speak(long_utterance, on_start=lambda: started.append(True))
    
    # Wait until speech starts
    t_start = time.time() + 3.0
    while not started and time.time() < t_start:
        time.sleep(0.05)
    
    # Also queue additional utterances behind it that must be purged
    tts_worker.speak("Queued utterance alpha that must be purged.")
    tts_worker.speak("Queued utterance beta that must be purged.")
    
    # Send purge stop signal
    time.sleep(0.15)
    tts_worker.stop_speaking()

    # Queue must be empty, is_speaking must be false
    assert tts_worker._queue.empty(), "TTS queue was not emptied by stop_speaking()"
    assert not tts_worker.is_speaking(), "is_speaking() returned True after stop_speaking()"
    print("  [OK] Instant purge killed audio hardware output and flushed pending queue.")

    # 3. Post-interruption recovery utterance
    recovery_done = []
    tts_worker.speak("Audio engine recovered cleanly.", on_complete=lambda: recovery_done.append(True))
    timeout = time.time() + 5.0
    while not recovery_done and time.time() < timeout:
        time.sleep(0.05)
    assert recovery_done, "TTS failed to synthesize post-interruption utterance"
    print("  [OK] Post-interruption recovery confirmed operational.")


def test_stt_vad_and_barge_in_module():
    print("\n--- [TEST 2/5] STT VAD Module, Ring Buffer & Calibrated Barge-In ---")
    
    # 1. Instance and class validation
    assert isinstance(stt_recorder, STTRecorder), "stt_recorder is not an instance of STTRecorder"
    
    # 2. Pre-roll ring buffer deque validation
    assert isinstance(stt_recorder._preroll, collections.deque), "_preroll must be a collections.deque"
    assert stt_recorder._preroll.maxlen == 13, f"_preroll maxlen must be 13 (got {stt_recorder._preroll.maxlen})"
    print("  [OK] Pre-roll ring buffer verified (deque maxlen=13, covers ~400ms at 16kHz).")

    # 3. Calibrated VAD / Barge-In configuration parameters
    assert settings.VAD_RMS_THRESHOLD == 350.0, f"Expected VAD_RMS_THRESHOLD=350.0, got {settings.VAD_RMS_THRESHOLD}"
    assert settings.VAD_SILENCE_SECONDS == 1.2, f"Expected VAD_SILENCE_SECONDS=1.2, got {settings.VAD_SILENCE_SECONDS}"
    assert settings.BARGE_IN_RMS_THRESHOLD == 450.0, f"Expected BARGE_IN_RMS_THRESHOLD=450.0, got {settings.BARGE_IN_RMS_THRESHOLD}"
    assert settings.BARGE_IN_FRAMES_REQUIRED == 2, f"Expected BARGE_IN_FRAMES_REQUIRED=2, got {settings.BARGE_IN_FRAMES_REQUIRED}"
    assert settings.BARGE_IN_GRACE_MS == 600, f"Expected BARGE_IN_GRACE_MS=600, got {settings.BARGE_IN_GRACE_MS}"
    print(f"  [OK] VAD Tuning: Threshold={settings.VAD_RMS_THRESHOLD} RMS, Silence Cutoff={settings.VAD_SILENCE_SECONDS}s.")
    print(f"  [OK] Calibrated Barge-In: Threshold={settings.BARGE_IN_RMS_THRESHOLD} RMS across {settings.BARGE_IN_FRAMES_REQUIRED} frames (~64ms).")
    print(f"  [OK] Acoustic Echo Guard: {settings.BARGE_IN_GRACE_MS}ms grace window enforced.")

    # 4. Verify barge-in transition doesn't drop audio when stop_barge_in_monitor is called
    with stt_recorder._lock:
        stt_recorder._mode = "BARGE_IN_MONITOR"
        # Simulate barge-in trigger transition to LISTENING
        stt_recorder._mode = "LISTENING"
    
    # Calling stop_barge_in_monitor while in LISTENING must NOT revert to OFF or drop audio
    stt_recorder.stop_barge_in_monitor()
    assert stt_recorder._mode == "LISTENING", f"Expected mode to stay LISTENING, got {stt_recorder._mode}"
    print("  [OK] Barge-in transition preserved: stop_barge_in_monitor does not drop LISTENING mode.")
    
    # Reset mode
    with stt_recorder._lock:
        stt_recorder._mode = "OFF"

    # 5. Interface signature validation
    assert callable(stt_recorder.start_recording), "start_recording must be callable"
    assert callable(stt_recorder.start_barge_in_monitor), "start_barge_in_monitor must be callable"
    assert callable(stt_recorder.stop_barge_in_monitor), "stop_barge_in_monitor must be callable"
    assert callable(stt_recorder.stop_and_transcribe), "stop_and_transcribe must be callable"
    print("  [OK] STT VAD and Barge-In interface signatures verified.")


def test_fast_path_os_intent_router():
    print("\n--- [TEST 3/5] Deterministic Fast-Path Intent Router (English & Hinglish) ---")

    # 1. Screen Lock tests
    assert parse_imperative_os_command("lock screen") == {"tool": "lock_screen", "args": {}}
    assert parse_imperative_os_command("lock the screen") == {"tool": "lock_screen", "args": {}}
    assert parse_imperative_os_command("lock my pc") == {"tool": "lock_screen", "args": {}}
    assert parse_imperative_os_command("lock workstation") == {"tool": "lock_screen", "args": {}}
    assert parse_imperative_os_command("screen lock") == {"tool": "lock_screen", "args": {}}
    print("  [OK] Fast-path Screen Lock patterns verified.")

    # 2. Screenshot tests (English + Hinglish)
    assert parse_imperative_os_command("take a screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("take screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("capture screen") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("capture screenshot") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("screenshot lo") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("screenshot kheecho") == {"tool": "take_screenshot", "args": {}}
    assert parse_imperative_os_command("screenshot capture") == {"tool": "take_screenshot", "args": {}}
    print("  [OK] Fast-path Screenshot patterns (English & Hinglish) verified.")

    # 3. Mute / Unmute tests (English + Hinglish toggle)
    assert parse_imperative_os_command("mute") == {"tool": "mute_volume", "args": {"state": None}}
    assert parse_imperative_os_command("unmute") == {"tool": "mute_volume", "args": {"state": None}}
    assert parse_imperative_os_command("mute audio") == {"tool": "mute_volume", "args": {"state": None}}
    assert parse_imperative_os_command("awaaz band") == {"tool": "mute_volume", "args": {"state": None}}
    print("  [OK] Fast-path Mute/Unmute patterns (English & Hinglish) verified.")

    # 4. Volume Set tests
    assert parse_imperative_os_command("set volume to 50") == {"tool": "set_volume", "args": {"level": 50}}
    assert parse_imperative_os_command("set volume 80") == {"tool": "set_volume", "args": {"level": 80}}
    assert parse_imperative_os_command("volume 30") == {"tool": "set_volume", "args": {"level": 30}}
    assert parse_imperative_os_command("set volume to 120") == {"tool": "set_volume", "args": {"level": 100}}  # Clamped
    print("  [OK] Fast-path Volume Set patterns and clamping verified.")

    # 5. Informational Queries and Non-OS commands MUST return None (route to LLM)
    assert parse_imperative_os_command("where are screenshots saved?") is None
    assert parse_imperative_os_command("how does screen lock work?") is None
    assert parse_imperative_os_command("what is the volume level?") is None
    assert parse_imperative_os_command("kahan saved hain screenshots?") is None
    assert parse_imperative_os_command("kaise lock karte hain screen?") is None
    assert parse_imperative_os_command("summarize the uploaded document") is None
    assert parse_imperative_os_command("remind me to call John in 5 minutes") is None
    assert parse_imperative_os_command("what is artificial intelligence?") is None
    print("  [OK] Informational queries and non-OS prompts correctly bypass fast-path to LLM.")

    # 6. Verify DIRECT_TOOL_REGISTRY includes all fast-path targets
    for tool_name in ["lock_screen", "take_screenshot", "mute_volume", "set_volume"]:
        assert tool_name in DIRECT_TOOL_REGISTRY, f"DIRECT_TOOL_REGISTRY missing {tool_name}"
    print("  [OK] DIRECT_TOOL_REGISTRY fully maps all fast-path handlers.")


def test_os_control_toggle_mute_lock_and_screenshot():
    print("\n--- [TEST 4/5] OS Control: Toggle Mute, Lock Screen & Screenshot Telemetry ---")
    
    # 1. mute_volume(None) toggle behavior
    current_vol = os_control.get_volume()
    if current_vol.get("status") == "success":
        initial_mute = bool(current_vol.get("muted"))
        print(f"  -> Current system mute state: {initial_mute}")
        
        # Toggle mute via None
        res_toggle1 = os_control.mute_volume(None)
        assert res_toggle1["status"] == "success", f"Toggle 1 failed: {res_toggle1}"
        assert res_toggle1["muted"] == (not initial_mute), "mute_volume(None) did not invert mute state"
        print(f"  -> Inverted mute state: {res_toggle1['muted']}")

        # Toggle back to restore initial state
        res_toggle2 = os_control.mute_volume(None)
        assert res_toggle2["status"] == "success", f"Toggle 2 failed: {res_toggle2}"
        assert res_toggle2["muted"] == initial_mute, "Second toggle did not restore original mute state"
        print(f"  -> Restored original mute state: {res_toggle2['muted']}")
        print("  [OK] mute_volume(None) bidirectional toggle verified.")
    else:
        print(f"  [INFO] Audio endpoint query not available in current session: {current_vol.get('message')}")
        sig = inspect.signature(os_control.mute_volume)
        assert sig.parameters["state"].default is None, "mute_volume state default must be None"
        print("  [OK] mute_volume signature verified with default state=None.")

    # 2. lock_screen signature and dry_run
    sig_lock = inspect.signature(os_control.lock_screen)
    assert "dry_run" in sig_lock.parameters, "lock_screen must take dry_run parameter"
    assert sig_lock.parameters["dry_run"].default is False, "dry_run must default to False"
    
    # Dry run test to prevent locking developer workstation
    res_lock = os_control.lock_screen(dry_run=True)
    assert res_lock["status"] == "success"
    assert res_lock.get("dry_run") is True
    assert "Workstation lock simulated" in res_lock["message"]
    print("  [OK] lock_screen signature (default False) & dry_run simulation verified.")

    # 3. take_screenshot path telemetry
    res_shot = os_control.take_screenshot()
    assert "status" in res_shot
    if res_shot["status"] == "success":
        assert "path" in res_shot, "Screenshot must return file 'path'"
        assert f"Screenshot captured and saved to '{res_shot['path']}'" == res_shot["message"]
        assert os.path.exists(res_shot["path"]), f"Screenshot file missing at: {res_shot['path']}"
        print(f"  [OK] take_screenshot telemetry returned valid path: {res_shot['path']}")
    else:
        assert "Display surface currently unavailable" in res_shot["message"]
        print(f"  [OK] take_screenshot gracefully handled display surface: {res_shot['message']}")


def test_llm_brain_system_prompt_rules():
    print("\n--- [TEST 5/5] LLM Brain Intent-Safe System Prompt & Tool Calling Rules ---")
    
    # 1. Prompt content check
    assert "CRITICAL TOOL CALLING RULES:" in SYSTEM_PROMPT, "SYSTEM_PROMPT missing CRITICAL TOOL CALLING RULES"
    assert "IMPERATIVE ACTION:" in SYSTEM_PROMPT, "SYSTEM_PROMPT missing IMPERATIVE ACTION specification"
    assert "INFORMATIONAL QUERY:" in SYSTEM_PROMPT, "SYSTEM_PROMPT missing INFORMATIONAL QUERY specification"
    print("  [OK] SYSTEM_PROMPT explicitly distinguishes imperative actions vs informational queries.")

    # 2. Verify registered tools
    expected_tools = {"set_volume", "mute_volume", "lock_screen", "take_screenshot", "launch_app", "create_reminder", "list_reminders"}
    assert expected_tools.issubset(set(TOOL_REGISTRY.keys())), f"Missing expected tools in TOOL_REGISTRY: {expected_tools - set(TOOL_REGISTRY.keys())}"
    print(f"  [OK] TOOL_REGISTRY verified with {len(TOOL_REGISTRY)} action and reminder tools.")

    # 3. Check groq_brain instance
    assert groq_brain.model == settings.GROQ_MODEL, f"groq_brain model mismatch: {groq_brain.model} vs {settings.GROQ_MODEL}"
    print(f"  [OK] GroqBrain instance initialized with model: {groq_brain.model}")


if __name__ == "__main__":
    print("======================================================================")
    print("  KAIRO MULTIMODAL INTERACTION, VAD, BARGE-IN & SAPI VERIFICATION")
    print("======================================================================")
    
    try:
        test_native_sapi_tts_multiturn_and_interruption()
        test_stt_vad_and_barge_in_module()
        test_fast_path_os_intent_router()
        test_os_control_toggle_mute_lock_and_screenshot()
        test_llm_brain_system_prompt_rules()
        print("\n======================================================================")
        print("  >>> ALL 5 VERIFICATION TEST SUITES PASSED SUCCESSFULLY [OK] <<<")
        print("======================================================================")
    finally:
        tts_worker.shutdown()
