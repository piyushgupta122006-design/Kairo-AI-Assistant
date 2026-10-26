import io
import logging
import threading
import time
from typing import Optional
import wave

from groq import Groq
import numpy as np

from config import settings

logger = logging.getLogger("kairo.stt")


class STTRecorder:
    """
    Microphone audio recorder and speech-to-text transcriber using sounddevice
    and Groq whisper-large-v3-turbo. Bypasses PyAudio for Python 3.14 compatibility.
    """

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self.client = Groq(api_key=settings.GROQ_API_KEY)
        self.model = settings.GROQ_STT_MODEL
        self._buffer: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._stream = None
        self._is_recording = False
        self._start_time: float = 0.0

    def _audio_callback(self, indata: np.ndarray, frames: int, time_info: dict, status: int) -> None:
        if status:
            logger.warning(f"Audio stream status flag: {status}")
        with self._lock:
            if self._is_recording:
                self._buffer.append(indata.copy())

    def start_recording(self) -> bool:
        """Start capturing audio from the default input device."""
        import sounddevice as sd

        with self._lock:
            if self._is_recording:
                logger.warning("Recording is already in progress.")
                return True

            self._buffer.clear()
            self._is_recording = True
            self._start_time = time.time()

        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                callback=self._audio_callback,
            )
            self._stream.start()
            logger.info("Microphone recording started.")
            return True
        except Exception as e:
            logger.error(f"Failed to start audio input stream: {e}")
            with self._lock:
                self._is_recording = False
            self._stream = None
            return False

    def stop_and_transcribe(self) -> Optional[str]:
        """
        Stop recording, package buffer into 16-bit WAV, and transcribe via Groq.
        Synchronous call - should be wrapped in asyncio.to_thread when called from async loop.
        """
        with self._lock:
            if not self._is_recording:
                return None
            self._is_recording = False

        # Stop and close the audio stream
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as e:
                logger.warning(f"Error closing audio stream: {e}")
            finally:
                self._stream = None

        with self._lock:
            if not self._buffer:
                logger.info("No audio frames were captured.")
                return None
            recorded_audio = np.concatenate(self._buffer, axis=0)
            self._buffer.clear()

        duration = len(recorded_audio) / self.sample_rate
        logger.info(f"Captured {duration:.2f} seconds of audio.")

        # Ignore tiny audio clips (under 0.3s)
        if duration < 0.3:
            logger.info("Captured audio is too brief to transcribe.")
            return None

        # Build in-memory WAV file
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

        # Call Groq Whisper transcription API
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
            return self._is_recording


stt_recorder = STTRecorder()
