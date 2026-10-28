import io
import logging
import threading
import time
from collections import deque
from typing import Callable, Optional
import wave

from groq import Groq
import numpy as np

from config import settings

logger = logging.getLogger("kairo.stt")

# Pre-roll: 400ms at 16kHz with 512-sample chunks = ~12.5 frames → 13
_PREROLL_FRAMES = 13
_CHUNK_SAMPLES = 512


class STTRecorder:
    """
    Microphone audio recorder and speech-to-text transcriber.
    Features:
    - Energy-based Voice Activity Detection (VAD) with auto-stop on silence.
    - Pre-roll ring buffer to capture first syllables before voice detection.
    - Barge-in monitor mode with acoustic echo guard (grace window).
    - Groq Whisper transcription.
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

        # VAD state
        self._speech_detected: bool = False
        self._last_speech_time: float = 0.0

        # Barge-in state
        self._barge_in_start_time: float = 0.0
        self._barge_in_frame_count: int = 0

        # Asyncio loop reference for threadsafe callbacks
        self._loop = None

        # Callbacks (set by callers)
        self._on_auto_stop: Optional[Callable] = None
        self._on_barge_in: Optional[Callable] = None

    # ------------------------------------------------------------------
    # Internal audio callback — runs on sounddevice C-thread
    # ------------------------------------------------------------------

    def _audio_callback(self, indata: np.ndarray, frames: int, time_info: dict, status: int) -> None:
        if status:
            logger.warning(f"Audio stream status flag: {status}")

        chunk = indata.copy()
        rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))

        with self._lock:
            mode = self._mode

            if mode == "OFF":
                return

            # Always maintain pre-roll ring buffer
            self._preroll.append(chunk)

            if mode == "LISTENING":
                self._handle_vad(chunk, rms)

            elif mode == "BARGE_IN_MONITOR":
                self._handle_barge_in(rms)

    def _handle_vad(self, chunk: np.ndarray, rms: float) -> None:
        """Called with _lock held."""
        threshold = settings.VAD_RMS_THRESHOLD
        silence_secs = settings.VAD_SILENCE_SECONDS

        if rms >= threshold:
            if not self._speech_detected:
                # First speech frame — prepend pre-roll to buffer
                self._speech_detected = True
                preroll_frames = list(self._preroll)
                self._buffer = preroll_frames + [chunk]
                logger.debug(f"VAD: speech detected (RMS={rms:.1f}), prepended {len(preroll_frames)} pre-roll frames.")
            else:
                self._buffer.append(chunk)
            self._last_speech_time = time.monotonic()
        else:
            if self._speech_detected:
                self._buffer.append(chunk)
                silence_elapsed = time.monotonic() - self._last_speech_time
                if silence_elapsed >= silence_secs:
                    # Silence threshold crossed — fire auto-stop
                    logger.info(f"VAD: {silence_elapsed:.2f}s silence after speech → auto-stop.")
                    self._mode = "OFF"
                    callback = self._on_auto_stop
                    if callback and self._loop:
                        import asyncio
                        asyncio.run_coroutine_threadsafe(callback(), self._loop)

    def _handle_barge_in(self, rms: float) -> None:
        """Called with _lock held."""
        grace_ms = settings.BARGE_IN_GRACE_MS
        threshold = settings.BARGE_IN_RMS_THRESHOLD
        frames_required = settings.BARGE_IN_FRAMES_REQUIRED

        elapsed_ms = (time.monotonic() - self._barge_in_start_time) * 1000
        if elapsed_ms < grace_ms:
            # Still in grace window — ignore audio to prevent self-barge-in
            return

        if rms >= threshold:
            self._barge_in_frame_count += 1
            logger.debug(f"Barge-in candidate: RMS={rms:.1f}, count={self._barge_in_frame_count}")
            if self._barge_in_frame_count >= frames_required:
                logger.info("Barge-in detected! Switching to LISTENING mode.")
                # Transition: switch to LISTENING, reset buffer, prepend pre-roll
                self._mode = "LISTENING"
                preroll_frames = list(self._preroll)
                self._buffer = preroll_frames
                self._speech_detected = True
                self._last_speech_time = time.monotonic()
                self._barge_in_frame_count = 0

                callback = self._on_barge_in
                if callback and self._loop:
                    import asyncio
                    asyncio.run_coroutine_threadsafe(callback(), self._loop)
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
            self._last_speech_time = 0.0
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
            logger.info("Microphone recording started (VAD active).")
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
        Applies 600ms grace window to prevent self-barge-in from speaker output.
        """
        import sounddevice as sd

        with self._lock:
            self._on_barge_in = on_barge_in
            self._on_auto_stop = on_auto_stop
            self._barge_in_start_time = time.monotonic()
            self._barge_in_frame_count = 0
            self._preroll.clear()

            if self._mode == "OFF":
                # Need to start stream
                start_stream = True
                self._mode = "BARGE_IN_MONITOR"
            else:
                # Stream already running — just switch mode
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
        If mode has already transitioned to LISTENING (via triggered barge-in),
        leaves the active recording stream intact without dropping user audio.
        """
        should_close = False
        with self._lock:
            if self._mode == "BARGE_IN_MONITOR":
                self._mode = "OFF"
                should_close = True
        if should_close:
            self._close_stream()
            logger.info("Barge-in monitor stopped.")

    def stop_and_transcribe(self) -> Optional[str]:
        """
        Stop recording, package buffer into 16-bit WAV, and transcribe via Groq.
        Synchronous — wrap in asyncio.to_thread when called from async loop.
        """
        with self._lock:
            if self._mode not in ("LISTENING", "BARGE_IN_MONITOR"):
                # Also handle case where VAD auto-stopped (mode = "OFF" but buffer has data)
                if not self._buffer:
                    return None
            self._mode = "OFF"

        self._close_stream()
        return self._finalize_and_transcribe()

    def _close_stream(self) -> None:
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as e:
                logger.warning(f"Error closing audio stream: {e}")
            finally:
                self._stream = None

    def _finalize_and_transcribe(self) -> Optional[str]:
        with self._lock:
            if not self._buffer:
                logger.info("No audio frames were captured.")
                return None
            recorded_audio = np.concatenate(self._buffer, axis=0)
            self._buffer.clear()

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
            )
            text = transcription.text.strip() if transcription.text else ""
            logger.info(f"Groq STT transcription: '{text}'")
            return text if text else None
        except Exception as e:
            logger.error(f"Groq STT transcription error: {e}")
            return None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._mode != "OFF"


stt_recorder = STTRecorder()
