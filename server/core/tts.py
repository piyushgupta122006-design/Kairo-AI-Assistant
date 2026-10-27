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
    Isolated background TTS worker around pyttsx3.
    Runs speech synthesis in a dedicated OS thread with COM initialization to prevent
    blocking the FastAPI asyncio event loop. Supports instant speech interruption and
    automatic _inLoop state recovery.
    """

    def __init__(self, rate: int = 180, volume: float = 1.0) -> None:
        self.rate = rate
        self.volume = volume
        self._queue: queue.Queue = queue.Queue()
        self._is_speaking = False
        self._engine = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

        self._thread = threading.Thread(
            target=self._worker_loop,
            name="Kairo-TTS-Thread",
            daemon=True,
        )
        self._thread.start()

    def _init_engine(self) -> None:
        """Initialize pyttsx3 SAPI5 engine inside the worker thread context."""
        try:
            import pyttsx3
            self._engine = pyttsx3.init("sapi5")
            self._engine.setProperty("rate", self.rate)
            self._engine.setProperty("volume", self.volume)
            logger.info("TTS SAPI5 Engine initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize pyttsx3 SAPI5 engine: {e}")
            self._engine = None

    def _worker_loop(self) -> None:
        # Initialize COM on the dedicated background thread for Windows SAPI5
        try:
            import comtypes  # type: ignore
            comtypes.CoInitialize()
        except Exception as e:
            logger.warning(f"COM initialization note: {e}")

        self._init_engine()

        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            cmd, payload, on_start, on_complete = item
            if cmd == "speak":
                if not self._engine:
                    self._init_engine()

                if self._engine:
                    with self._lock:
                        self._is_speaking = True

                    if on_start:
                        try:
                            on_start()
                        except Exception as cb_err:
                            logger.error(f"Error in on_start callback: {cb_err}")

                    try:
                        # Reset any lingering inLoop state from prior interrupted speech
                        if getattr(self._engine, "_inLoop", False):
                            self._engine._inLoop = False

                        self._engine.say(payload)
                        self._engine.runAndWait()
                    except Exception as speak_err:
                        logger.error(f"pyttsx3 execution error: {speak_err}")
                        if getattr(self._engine, "_inLoop", False):
                            self._engine._inLoop = False
                        if hasattr(self._engine, "proxy") and hasattr(self._engine.proxy, "setBusy"):
                            try:
                                self._engine.proxy.setBusy(False)
                            except Exception:
                                pass
                    finally:
                        if getattr(self._engine, "_inLoop", False):
                            self._engine._inLoop = False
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
        # Explicitly drain all pending items from the speech queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                break

        with self._lock:
            if self._is_speaking and self._engine:
                try:
                    self._engine.stop()
                except Exception as e:
                    logger.warning(f"Error stopping TTS engine (guarded): {e}")
                if getattr(self._engine, "_inLoop", False):
                    self._engine._inLoop = False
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
