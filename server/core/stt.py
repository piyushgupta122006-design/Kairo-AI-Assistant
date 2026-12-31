import io
import logging
import threading
import time
import unicodedata
from collections import deque
from typing import Any, Callable, List, Optional
import wave

from groq import Groq
import numpy as np

from config import settings

logger = logging.getLogger("kairo.stt")

# Pre-roll: 400ms at 16kHz with 512-sample chunks = ~12.5 frames → 13
_PREROLL_FRAMES = 13
_CHUNK_SAMPLES = 512

# Blacklist of known Groq Whisper silence / background noise hallucinations
WHISPER_HALLUCINATIONS = {
    "thank you",
    "thank you.",
    "thanks for watching.",
    "thank you for watching.",
    "you",
    "bye.",
    ".",
    "...",
    "subtitles by the amara.org community",
    "who's live",
    "who's live.",
    "who is live",
    "23%.",
    "23%",
}

# Whisper STT domain context biasing prompt to eliminate phonetic drift on assistant commands
WHISPER_CONTEXT_PROMPT: str = (
    "Kairo, system status, battery percentage, screenshot, reminder, volume, mute volume, unmute, lock screen, CPU, RAM, drink water, uploaded file, document, PDF, what is on my screen, analyze screen, mere screen par kya hai, screen mat dekho."
)


# Common short affirmations/negations preserved even when repeated 3+ times
_SHORT_REPEAT_EXEMPT = {"no", "yes", "ok"}


def _tokenize_transcript(text: str) -> List[str]:
    """Split on whitespace and punctuation/symbols while keeping Unicode combining marks attached."""
    cleaned = "".join(
        ch if (ch == "'" or unicodedata.category(ch)[0] in ("L", "N", "M")) else " "
        for ch in text
    )
    return [
        tok
        for raw_tok in cleaned.split()
        if (tok := raw_tok.strip("'")) and any(ch.isalnum() for ch in tok)
    ]


def is_whisper_junk(raw_text: str) -> bool:
    """Return True for empty, hallucinated, symbol-only, single-letter, or repeated short-token noise."""
    if not raw_text:
        return True
    clean = raw_text.lower().strip()
    if len(clean) < 2 or clean in WHISPER_HALLUCINATIONS:
        return True

    tokens = _tokenize_transcript(clean)
    if not tokens:
        return True

    # Drop isolated or repeated single-letter-only fragments (e.g., "I.", "A.", "O.", "e", "A. A. A. A.")
    if all(len(tok) == 1 and tok.isalpha() for tok in tokens):
        return True

    # Drop repeated short-token gibberish (e.g., "ah ah ah", "uh uh uh", "ha ha ha")
    # while keeping explicit emphatic replies ("no no no", "yes yes yes", "ok ok ok").
    if (
        len(tokens) >= 3
        and len(set(tokens)) == 1
        and len(tokens[0]) <= 3
        and tokens[0] not in _SHORT_REPEAT_EXEMPT
    ):
        return True

    return False


def compute_voice_band_ratio(chunk: np.ndarray, sample_rate: int = 16000) -> float:
    """
    Calculate the ratio of spectral energy in the human voice band (85Hz - 3400Hz)
    versus total spectral energy using Real FFT (np.fft.rfft).
    Rejects low-frequency fan/AC rumble (<80Hz) and high-frequency clicks/clatter (>3500Hz).
    Automatically squeezes input chunks to ensure 1D shape compatibility.
    """
    chunk_1d = np.squeeze(chunk).astype(np.float32)
    if chunk_1d.ndim != 1 or len(chunk_1d) == 0:
        return 0.0

    fft_vals = np.fft.rfft(chunk_1d)
    psd = np.abs(fft_vals) ** 2
    total_energy = float(np.sum(psd))
    if total_energy < 1e-6:
        return 0.0
    freqs = np.fft.rfftfreq(len(chunk_1d), d=1.0 / sample_rate)
    vocal_mask = (freqs >= 85.0) & (freqs <= 3400.0)
    vocal_energy = float(np.sum(psd[vocal_mask]))
    return float(vocal_energy / total_energy)


class STTRecorder:
    """
    Microphone audio recorder and speech-to-text transcriber with 2-stage DSP:
    Features:
    - 2-stage DSP Voice Activity Detection (RMS threshold + FFT 85Hz-3400Hz vocal band ratio).
    - Adaptive ambient noise floor tracking (EMA during silence).
    - 2-frame consecutive speech qualification before starting capture.
    - Pre-roll ring buffer (400ms) to preserve first syllables.
    - Dynamic laptop speaker-bleed calibration in BARGE_IN_MONITOR mode.
    - Whisper hallucination filtering for clean silent drops.
    Bypasses PyAudio for Python 3.14 compatibility via sounddevice.
    """

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self.client = Groq(api_key=settings.GROQ_API_KEY)
        self.model = settings.GROQ_STT_MODEL

        self._buffer: list[np.ndarray] = []
        self._preroll: deque = deque(maxlen=_PREROLL_FRAMES)
        self._lock = threading.Lock()
        self._stream = None

        # Mode: "OFF" | "LISTENING" | "BARGE_IN_MONITOR"
        self._mode: str = "OFF"

        # DSP VAD state
        self._noise_floor: float = 30.0
        self._vad_consecutive_speech_frames: int = 0
        self._speech_detected: bool = False
        self._last_speech_time: float = 0.0
        self._recording_start_time: float = 0.0

        # Dynamic Barge-In & Speaker Bleed Calibration state
        self._auto_barge_in_enabled: bool = True
        self._barge_in_start_time: float = 0.0
        self._barge_in_frame_count: int = 0
        self._speaker_bleed_rms: float = 0.0
        self._barge_in_drain_until: float = 0.0
        self._tts_speech_end_time: float = 0.0
        self._barge_in_lockout_ms: float = 200.0
        self._tts_onset_blanking_ms: float = 500.0
        self._tts_onset_max_wait_ms: float = 1200.0
        self._tts_onset_pending: bool = False
        self._tts_onset_time: Optional[float] = None

        # Asyncio loop reference for threadsafe callbacks
        self._loop = None

        # Callbacks (set by callers)
        self._on_auto_stop: Optional[Callable] = None
        self._on_barge_in: Optional[Callable] = None

    def _dispatch_async_callback(self, callback: Optional[Callable], name: str = "callback") -> None:
        """Dispatch coroutine callback to the asyncio event loop and log any unhandled exceptions."""
        if not callback or not self._loop or not self._loop.is_running():
            return
        import asyncio

        future = asyncio.run_coroutine_threadsafe(callback(), self._loop)

        def _on_future_done(fut: Any) -> None:
            try:
                exc = fut.exception()
                if exc:
                    logger.error(f"Unhandled exception in STT {name} callback: {exc}", exc_info=exc)
            except Exception as err:
                logger.error(f"Error checking future in STT {name}: {err}", exc_info=True)

        future.add_done_callback(_on_future_done)

    # ------------------------------------------------------------------
    # Internal audio callback — runs on sounddevice C-thread
    # ------------------------------------------------------------------

    def _audio_callback(self, indata: np.ndarray, frames: int, time_info: dict, status: int) -> None:
        try:
            if status:
                logger.warning(f"Audio stream status flag: {status}")

            chunk = indata.copy()
            rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
            voice_ratio = compute_voice_band_ratio(chunk, self.sample_rate)

            with self._lock:
                mode = self._mode

                if mode == "OFF":
                    return

                # Only maintain pre-roll ring buffer during non-barge-in monitoring
                # to prevent capturing Kairo's own speaker output
                if mode != "BARGE_IN_MONITOR":
                    self._preroll.append(chunk)

                if mode == "LISTENING":
                    self._handle_vad(chunk, rms, voice_ratio)

                elif mode == "BARGE_IN_MONITOR":
                    self._handle_barge_in(rms, voice_ratio)
        except Exception as err:
            logger.error(f"Error in audio callback: {err}")

    def _handle_vad(self, chunk: np.ndarray, rms: float, voice_ratio: float) -> None:
        """Called with _lock held."""
        # Acoustic drain window: drop lingering speaker echo immediately post-barge-in
        if time.monotonic() < self._barge_in_drain_until:
            return

        silence_secs = settings.VAD_SILENCE_SECONDS
        rms_threshold = max(settings.VAD_RMS_THRESHOLD, self._noise_floor * 3.0)
        is_voice_candidate = (rms >= rms_threshold) and (voice_ratio >= settings.VAD_VOICE_RATIO_THRESHOLD)

        if not self._speech_detected:
            # Check initial silence timeout (user started listening but spoke nothing)
            if (time.monotonic() - self._recording_start_time) >= settings.VAD_MAX_INITIAL_SILENCE_SECONDS:
                logger.info("VAD: No speech detected within initial silence timeout -> auto-closing.")
                self._mode = "OFF"
                self._dispatch_async_callback(self._on_auto_stop, "initial_silence_auto_stop")
                return

            if is_voice_candidate:
                self._vad_consecutive_speech_frames += 1
                if self._vad_consecutive_speech_frames >= 2:
                    # 2 consecutive vocal frames detected — open speech capture
                    self._speech_detected = True
                    preroll_frames = list(self._preroll)
                    self._buffer = preroll_frames
                    self._last_speech_time = time.monotonic()
                    logger.debug(
                        f"VAD: speech detected (RMS={rms:.1f}, ratio={voice_ratio:.2f}, noise_floor={self._noise_floor:.1f}), "
                        f"prepended {len(preroll_frames)} pre-roll frames."
                    )
            else:
                self._vad_consecutive_speech_frames = 0
                # Exponential moving average tracking of ambient noise floor during silence
                self._noise_floor = 0.95 * self._noise_floor + 0.05 * rms
                self._noise_floor = float(np.clip(self._noise_floor, 15.0, 250.0))
        else:
            # Active speech capture in progress
            self._buffer.append(chunk)
            now = time.monotonic()
            active_speech_rms_threshold = max(settings.VAD_RMS_THRESHOLD, self._noise_floor * 2.5)
            is_ongoing_speech = (rms >= active_speech_rms_threshold) and (voice_ratio >= settings.VAD_VOICE_RATIO_THRESHOLD)

            if is_ongoing_speech:
                self._last_speech_time = now

            silence_elapsed = now - self._last_speech_time
            total_elapsed = now - self._recording_start_time

            if silence_elapsed >= silence_secs:
                logger.info(f"VAD: {silence_elapsed:.2f}s silence after speech → auto-stop.")
                self._mode = "OFF"
                self._dispatch_async_callback(self._on_auto_stop, "vad_auto_stop")
            elif total_elapsed >= settings.VAD_MAX_RECORDING_SECONDS:
                logger.info(
                    f"VAD: Max recording ceiling ({total_elapsed:.2f}s >= {settings.VAD_MAX_RECORDING_SECONDS}s) reached → auto-stop."
                )
                self._mode = "OFF"
                self._dispatch_async_callback(self._on_auto_stop, "vad_max_recording_auto_stop")

    def _handle_barge_in(self, rms: float, voice_ratio: float) -> None:
        """Called with _lock held."""
        if not self._auto_barge_in_enabled:
            return
        now = time.monotonic()
        # Guard against triggering if within post-TTS acoustic lockout window
        if now < self._barge_in_drain_until:
            return

        grace_ms = settings.BARGE_IN_GRACE_MS
        frames_required = settings.BARGE_IN_FRAMES_REQUIRED

        elapsed_ms = (now - self._barge_in_start_time) * 1000
        if self._tts_onset_pending:
            if elapsed_ms > self._tts_onset_max_wait_ms:
                # Startup window expired without audible TTS; prevent late headphone speech from poisoning bleed
                self._tts_onset_pending = False
            elif rms >= settings.VAD_RMS_THRESHOLD and voice_ratio >= settings.BARGE_IN_VOICE_RATIO_THRESHOLD:
                self._tts_onset_time = now
                self._tts_onset_pending = False

        in_onset_blanking = (
            self._tts_onset_time is not None
            and (now - self._tts_onset_time) * 1000 < self._tts_onset_blanking_ms
        )
        if elapsed_ms < grace_ms or in_onset_blanking:
            # Calibrate peak laptop speaker bleed during grace and TTS-onset blanking windows
            if rms > self._speaker_bleed_rms:
                self._speaker_bleed_rms = rms
            return

        # After grace window: keep updating speaker bleed with exponential decay when not in candidate frame
        if self._barge_in_frame_count == 0:
            self._speaker_bleed_rms = self._speaker_bleed_rms * 0.995

        # After grace window: require signal above speaker bleed + vocal band ratio
        barge_threshold = max(settings.BARGE_IN_RMS_MIN, self._speaker_bleed_rms * 1.65)
        is_barge_in = (rms >= barge_threshold) and (voice_ratio >= settings.BARGE_IN_VOICE_RATIO_THRESHOLD)

        if is_barge_in:
            self._barge_in_frame_count += 1
            logger.debug(
                f"Barge-in candidate: RMS={rms:.1f} (thresh={barge_threshold:.1f}), "
                f"ratio={voice_ratio:.2f}, count={self._barge_in_frame_count}"
            )
            if self._barge_in_frame_count >= frames_required:
                logger.info(
                    f"Barge-in detected! RMS={rms:.1f} (bleed={self._speaker_bleed_rms:.1f}, "
                    f"ratio={voice_ratio:.2f}) → Switching to LISTENING mode."
                )
                self._mode = "LISTENING"
                self._buffer = []  # NEVER prepend pre-roll on barge-in, as it contains Kairo's TTS audio!
                self._speech_detected = False
                self._vad_consecutive_speech_frames = 0
                self._recording_start_time = now
                self._barge_in_drain_until = now + 0.22  # 220ms drain window
                self._barge_in_frame_count = 0
                self._speaker_bleed_rms = 0.0
                self._tts_onset_pending = False
                self._tts_onset_time = None

                self._dispatch_async_callback(self._on_barge_in, "barge_in")
        else:
            self._barge_in_frame_count = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_event_loop(self, loop) -> None:
        """Register the asyncio event loop for threadsafe callbacks."""
        self._loop = loop

    def start_recording(self, on_auto_stop: Optional[Callable] = None) -> bool:
        """Start VAD-enabled microphone capture in LISTENING mode."""
        import sounddevice as sd

        with self._lock:
            if self._mode != "OFF":
                logger.warning("Recording already in progress.")
                return True

            self._buffer.clear()
            self._preroll.clear()
            self._speech_detected = False
            self._vad_consecutive_speech_frames = 0
            self._last_speech_time = 0.0
            self._recording_start_time = time.monotonic()
            self._barge_in_drain_until = 0.0
            self._on_auto_stop = on_auto_stop
            self._mode = "LISTENING"

        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                blocksize=_CHUNK_SAMPLES,
                callback=self._audio_callback,
            )
            self._stream.start()
            logger.info("Microphone recording started (2-stage DSP VAD active).")
            return True
        except Exception as e:
            logger.error(f"Failed to start audio input stream: {e}")
            with self._lock:
                self._mode = "OFF"
            self._stream = None
            return False

    def start_barge_in_monitor(
        self,
        on_barge_in: Optional[Callable] = None,
        on_auto_stop: Optional[Callable] = None,
    ) -> None:
        """
        Switch to BARGE_IN_MONITOR mode. Listens for user speech while assistant is speaking.
        Calibrates speaker bleed during first 800ms before monitoring.
        """
        import sounddevice as sd

        with self._lock:
            if not self._auto_barge_in_enabled:
                logger.debug("Auto-barge-in disabled; skipping barge-in monitor stream.")
                return
            self._on_barge_in = on_barge_in
            self._on_auto_stop = on_auto_stop
            self._barge_in_start_time = time.monotonic()
            self._barge_in_frame_count = 0
            self._speaker_bleed_rms = 0.0
            self._barge_in_drain_until = 0.0
            self._tts_onset_pending = True
            self._tts_onset_time = None
            self._preroll.clear()
            self._buffer.clear()

            if self._mode == "OFF":
                start_stream = True
                self._mode = "BARGE_IN_MONITOR"
            else:
                start_stream = False
                self._mode = "BARGE_IN_MONITOR"

        if start_stream:
            try:
                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=_CHUNK_SAMPLES,
                    callback=self._audio_callback,
                )
                self._stream.start()
                logger.info("Barge-in monitor stream started.")
            except Exception as e:
                logger.error(f"Failed to start barge-in stream: {e}")
                with self._lock:
                    self._mode = "OFF"
        else:
            logger.info("Barge-in monitor activated on existing stream.")

    def stop_barge_in_monitor(self) -> None:
        """
        Stop barge-in monitoring and return to OFF mode.
        If mode has transitioned to LISTENING:
        - If genuine speech was already detected (self._speech_detected is True),
          leaves the active recording stream intact without dropping user audio.
        - If actual speech has NOT been detected (self._speech_detected is False),
          treats this as a false speech-tail reverb trigger, cleanly forces
          self._mode to 'OFF', clears the audio buffer, and closes the stream.
        Engages a 200ms acoustic lockout timer to reject lingering room reflections.
        """
        should_close = False
        with self._lock:
            self._barge_in_drain_until = time.monotonic() + (self._barge_in_lockout_ms / 1000.0)
            self._tts_speech_end_time = time.monotonic()
            self._tts_onset_pending = False
            self._tts_onset_time = None

            if self._mode == "BARGE_IN_MONITOR":
                self._mode = "OFF"
                should_close = True
            elif self._mode == "LISTENING" and not self._speech_detected:
                logger.info(
                    "Ghost barge-in prevented: mode was LISTENING on TTS completion without confirmed speech. Forcing OFF."
                )
                self._mode = "OFF"
                self._buffer.clear()
                should_close = True

        if should_close:
            self._close_stream()
            logger.info("Barge-in monitor stopped.")

    def stop_and_transcribe(self) -> Optional[str]:
        """
        Stop recording, atomically extract buffer into 16-bit WAV, and transcribe via Groq.
        Synchronous — wrap in asyncio.to_thread when called from async loop.
        """
        with self._lock:
            frames = list(self._buffer)
            self._buffer.clear()
            self._mode = "OFF"

        self._close_stream()
        if not frames:
            return None
        return self._finalize_and_transcribe(frames)

    def _close_stream_obj(self, stream: Any) -> None:
        try:
            stream.stop()
            stream.close()
        except Exception as e:
            logger.warning(f"Error closing audio stream: {e}")

    def _close_stream(self) -> None:
        with self._lock:
            stream = self._stream
            self._stream = None
        if stream is not None:
            self._close_stream_obj(stream)

    def _finalize_and_transcribe(self, frames: List[np.ndarray]) -> Optional[str]:
        if not frames:
            logger.info("No audio frames were captured.")
            return None
        recorded_audio = np.concatenate(frames, axis=0)

        duration = len(recorded_audio) / self.sample_rate
        logger.info(f"Captured {duration:.2f}s of audio for transcription.")

        if duration < 0.3:
            logger.info("Captured audio too brief to transcribe.")
            return None

        # Build in-memory WAV
        wav_buffer = io.BytesIO()
        try:
            with wave.open(wav_buffer, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)  # 16-bit PCM
                wf.setframerate(self.sample_rate)
                wf.writeframes(recorded_audio.tobytes())
            wav_buffer.seek(0)
        except Exception as e:
            logger.error(f"Error encoding WAV buffer: {e}")
            return None

        # Groq Whisper transcription
        try:
            transcription = self.client.audio.transcriptions.create(
                file=("speech.wav", wav_buffer.getvalue(), "audio/wav"),
                model=self.model,
                language="en",
                temperature=0.0,
                prompt=WHISPER_CONTEXT_PROMPT,
            )
            raw_text = transcription.text.strip() if transcription.text else ""

            # Filter Whisper silence/noise hallucinations and structural junk artifacts
            if is_whisper_junk(raw_text):
                logger.info(f"Filtered Whisper hallucination/silence artifact: '{raw_text}'")
                return None

            logger.info(f"Groq STT transcription: '{raw_text}'")
            return raw_text if raw_text else None
        except Exception as e:
            logger.error(f"Groq STT transcription error: {e}")
            return None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._mode != "OFF"

    @property
    def speech_detected(self) -> bool:
        with self._lock:
            return self._speech_detected

    @property
    def auto_barge_in_enabled(self) -> bool:
        with self._lock:
            return self._auto_barge_in_enabled

    def set_auto_barge_in(self, enabled: bool) -> bool:
        """Enable or disable automatic VAD barge-in during TTS playback.
        Disabling mid-utterance detaches and closes any active BARGE_IN_MONITOR stream
        without interrupting an active manual LISTENING recording.
        """
        new_val = bool(enabled)
        stream_to_close = None
        with self._lock:
            self._auto_barge_in_enabled = new_val
            if not new_val and self._mode == "BARGE_IN_MONITOR":
                self._mode = "OFF"
                self._barge_in_frame_count = 0
                self._speaker_bleed_rms = 0.0
                self._tts_onset_pending = False
                self._tts_onset_time = None
                stream_to_close = self._stream
                self._stream = None

        if stream_to_close is not None:
            self._close_stream_obj(stream_to_close)
            logger.info("Auto-barge-in disabled mid-utterance: monitor stream closed.")
        else:
            logger.info(f"Auto-barge-in set to {'ON' if new_val else 'OFF'}.")
        return new_val


stt_recorder = STTRecorder()
