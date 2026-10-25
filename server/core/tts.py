import logging
import queue
import threading
from typing import Callable, Optional

logger = logging.getLogger("kairo.tts")


class TTSWorker:
    """
    Isolated background TTS worker around pyttsx3.
    Runs speech synthesis in a dedicated OS thread with a queue to prevent
    blocking the FastAPI asyncio event loop. Supports instant speech interruption.
    """

    def __init__(self, rate: int = 185, volume: float = 1.0) -> None:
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

    def _worker_loop(self) -> None:
        # Initialize COM on the background thread for Windows SAPI5
        try:
            import comtypes  # type: ignore
            comtypes.CoInitialize()
        except Exception as e:
            logger.warning(f"COM initialization note: {e}")

        try:
            import pyttsx3
            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", self.rate)
            self._engine.setProperty("volume", self.volume)
            logger.info("TTS Engine initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize pyttsx3 engine: {e}")
            self._engine = None

        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            cmd, payload, on_start, on_complete = item
            if cmd == "speak" and self._engine:
                with self._lock:
                    self._is_speaking = True

                if on_start:
                    try:
                        on_start()
                    except Exception as cb_err:
                        logger.error(f"Error in on_start callback: {cb_err}")

                try:
                    self._engine.say(payload)
                    self._engine.runAndWait()
                except Exception as speak_err:
                    logger.error(f"pyttsx3 execution error: {speak_err}")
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
        # Drain the speech queue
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
                    logger.warning(f"Error stopping TTS engine: {e}")
            self._is_speaking = False

    @property
    def is_speaking(self) -> bool:
        """Check whether the worker is currently voicing an utterance."""
        with self._lock:
            return self._is_speaking

    def shutdown(self) -> None:
        """Gracefully terminate the background TTS thread."""
        self.stop_speaking()
        self._stop_event.set()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


# Global singleton instance
tts_worker = TTSWorker()
