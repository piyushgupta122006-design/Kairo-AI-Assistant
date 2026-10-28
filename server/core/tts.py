import logging
import queue
import threading
from typing import Callable, Optional

logger = logging.getLogger("kairo.tts")


class _CallableBool:
    """Helper enabling is_speaking to work both as a boolean attribute and as a callable."""

    def __init__(self, value: bool) -> None:
        self._val = bool(value)

    def __call__(self) -> bool:
        return self._val

    def __bool__(self) -> bool:
        return self._val

    def __eq__(self, other: object) -> bool:
        return self._val == bool(other)

    def __repr__(self) -> str:
        return repr(self._val)


class TTSWorker:
    """
    Isolated background TTS worker using native Windows SAPI SpVoice via comtypes.
    Runs speech synthesis in a dedicated OS thread with COM initialization.
    Supports instant speech interruption via SVSFPurgeBeforeSpeak.
    Permanently fixes the pyttsx3 _inLoop multi-turn playback bug.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._is_speaking = False
        self._voice = None  # comtypes SpVoice — created inside worker thread
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        self._thread = threading.Thread(
            target=self._worker_loop,
            name="Kairo-TTS-Thread",
            daemon=True,
        )
        self._thread.start()

    def _init_voice(self) -> None:
        """Initialize native SAPI SpVoice inside the worker thread context."""
        try:
            import comtypes
            import comtypes.client  # type: ignore
            comtypes.CoInitialize()
            self._voice = comtypes.client.CreateObject("SAPI.SpVoice")
            self._voice.Volume = 100
            self._voice.Rate = 1
            logger.info("TTS native SAPI SpVoice initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize SAPI SpVoice: {e}")
            self._voice = None

    def _worker_loop(self) -> None:
        self._init_voice()

        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            cmd, payload, on_start, on_complete = item
            if cmd == "speak":
                if not self._voice:
                    self._init_voice()

                if self._voice:
                    with self._lock:
                        self._is_speaking = True

                    if on_start:
                        try:
                            on_start()
                        except Exception as cb_err:
                            logger.error(f"Error in on_start callback: {cb_err}")

                    try:
                        # Synchronous speak — blocks until utterance finishes
                        self._voice.Speak(payload, 0)
                    except Exception as speak_err:
                        logger.error(f"SAPI SpVoice speak error: {speak_err}")
                    finally:
                        with self._lock:
                            self._is_speaking = False

                        if on_complete:
                            try:
                                on_complete()
                            except Exception as cb_err:
                                logger.error(f"Error in on_complete callback: {cb_err}")

            self._queue.task_done()

        # Clean up COM when terminating
        try:
            import comtypes  # type: ignore
            comtypes.CoUninitialize()
        except Exception:
            pass

    def speak(
        self,
        text: str,
        on_start: Optional[Callable[[], None]] = None,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        """Enqueue an utterance for non-blocking speech playback."""
        clean_text = text.strip() if text else ""
        if not clean_text:
            return
        self._queue.put(("speak", clean_text, on_start, on_complete))

    def stop_speaking(self) -> None:
        """Interrupt any ongoing utterance immediately and flush pending queue."""
        # Drain all pending items first so interrupted speech is not resumed
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                break

        with self._lock:
            if self._voice:
                try:
                    # SVSFPurgeBeforeSpeak (1) | SVSFlagsAsync (2) = 3
                    # Instantly kills active audio hardware output and returns immediately
                    self._voice.Speak("", 3)
                except Exception as e:
                    logger.warning(f"Error purging SAPI speech (guarded): {e}")
            self._is_speaking = False

    @property
    def is_speaking(self) -> _CallableBool:
        """Check whether the worker is currently voicing an utterance (supports callable and bool)."""
        with self._lock:
            return _CallableBool(self._is_speaking)

    def shutdown(self) -> None:
        """Gracefully terminate the background TTS thread."""
        self.stop_speaking()
        self._stop_event.set()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


# Global singleton instance
tts_worker = TTSWorker()
