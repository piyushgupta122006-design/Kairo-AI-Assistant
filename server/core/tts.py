import logging
import queue
import threading
from typing import Callable, Optional

logger = logging.getLogger("kairo.tts")


# SAPI 5.x SpeechVoiceSpeakFlags
SVSF_DEFAULT = 0
SVS_FLAGS_ASYNC = 1
SVS_PURGE_BEFORE_SPEAK = 2
SVS_FLAGS_PURGE = SVS_PURGE_BEFORE_SPEAK | SVS_FLAGS_ASYNC  # 3 (instant hardware purge)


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
    Uses asynchronous speech flags (SVSFlagsAsync = 1) for responsive execution.
    Executes instant hardware purge (SVSFPurgeBeforeSpeak | SVSFlagsAsync = 3)
    strictly within the dedicated COM STA thread apartment to kill physical audio instantly.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._is_speaking = False
        self._needs_hardware_purge = False
        self._voice = None  # comtypes SpVoice — created inside worker thread
        self._stop_event = threading.Event()
        self._interrupt_event = threading.Event()
        self._purge_done_event = threading.Event()
        self._lock = threading.Lock()
        self._generation = 0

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

    def _take_purge_state_locked(self) -> bool:
        """Capture and reset purge flags while self._lock is already held."""
        needs_purge = self._needs_hardware_purge
        self._needs_hardware_purge = False
        self._is_speaking = False
        self._interrupt_event.clear()
        return needs_purge

    def _execute_hardware_purge(self, needs_purge: bool) -> None:
        """Execute SAPI hardware purge and signal completion outside self._lock."""
        if needs_purge and self._voice:
            try:
                # SVSFPurgeBeforeSpeak (2) | SVSFlagsAsync (1) = 3
                # Instantly kills active audio hardware output buffer
                self._voice.Speak("", SVS_FLAGS_PURGE)
            except Exception as e:
                logger.warning(f"Error purging SAPI speech (STA thread): {e}")

        self._purge_done_event.set()

    def _execute_purge(self) -> None:
        """Execute hardware audio purge within the dedicated COM STA thread apartment."""
        with self._lock:
            needs_purge = self._take_purge_state_locked()
        self._execute_hardware_purge(needs_purge)

    def _worker_loop(self) -> None:
        self._init_voice()

        while not self._stop_event.is_set():
            try:
                item = self._queue.get(timeout=0.05)
            except queue.Empty:
                if self._interrupt_event.is_set():
                    self._execute_purge()
                continue

            if item is None:
                self._queue.task_done()
                break

            if len(item) == 5:
                cmd, payload, on_start, on_complete, item_gen = item
            else:
                cmd, payload, on_start, on_complete = item
                item_gen = 0

            if cmd == "purge":
                self._execute_purge()
                self._queue.task_done()
                continue

            if cmd == "speak":
                stale_needs_purge: Optional[bool] = None
                with self._lock:
                    if item_gen < self._generation:
                        stale_needs_purge = self._take_purge_state_locked()
                    else:
                        self._is_speaking = True
                        self._needs_hardware_purge = True
                        self._interrupt_event.clear()

                if stale_needs_purge is not None:
                    self._execute_hardware_purge(stale_needs_purge)
                    self._queue.task_done()
                    continue

                if not self._voice:
                    self._init_voice()

                if self._voice:
                    if on_start:
                        try:
                            on_start()
                        except Exception as cb_err:
                            logger.error(f"Error in on_start callback: {cb_err}")

                    interrupted = False
                    try:
                        if self._interrupt_event.is_set():
                            interrupted = True
                        else:
                            # Asynchronous non-blocking speak (SVSFlagsAsync = 1)
                            # Starts playback without blocking the STA worker thread
                            self._voice.Speak(payload, SVS_FLAGS_ASYNC)

                            # Responsive wait loop inside dedicated COM STA thread apartment
                            while not self._stop_event.is_set():
                                # Slicing wait up to 20ms; wakes immediately if barge-in interrupt is signaled
                                if self._interrupt_event.wait(timeout=0.02):
                                    interrupted = True
                                    break

                                # Check if speech finished rendering
                                # RunningState == 1 (SPRS_DONE) indicates playback complete
                                try:
                                    if self._voice.Status.RunningState == 1:
                                        break
                                except Exception:
                                    break

                    except Exception as speak_err:
                        logger.error(f"SAPI SpVoice speak error: {speak_err}")
                    finally:
                        if interrupted or self._interrupt_event.is_set():
                            self._execute_purge()
                        else:
                            with self._lock:
                                self._is_speaking = False
                                self._needs_hardware_purge = False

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
        with self._lock:
            gen = self._generation
        self._queue.put(("speak", clean_text, on_start, on_complete, gen))

    def stop_speaking(self) -> None:
        """Interrupt any ongoing utterance immediately and flush pending queue."""
        # 1. Drain all pending items from queue immediately
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                break

        # 2. Advance generation and signal interrupt event
        with self._lock:
            self._generation += 1
            self._is_speaking = False
            self._purge_done_event.clear()
            self._interrupt_event.set()

        # 3. If called from the worker thread, execute purge directly
        if threading.current_thread() == self._thread:
            self._execute_purge()

    @property
    def is_speaking(self) -> _CallableBool:
        """Check whether the worker is currently voicing an utterance (supports callable and bool)."""
        with self._lock:
            return _CallableBool(self._is_speaking)

    def shutdown(self) -> None:
        """Gracefully terminate the background TTS thread."""
        self.stop_speaking()
        self._stop_event.set()
        self._interrupt_event.set()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


# Global singleton instance
tts_worker = TTSWorker()
