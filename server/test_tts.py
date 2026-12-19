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

from server.core.tts import SVS_FLAGS_PURGE, TTSWorker, tts_worker
from server.tools import os_control


def test_tts_playback():
    print("[TEST 1/4] Testing TTS playback and callbacks...")
    started = []
    completed = []

    def on_start():
        started.append(True)
        print("  -> on_start callback fired")

    def on_complete():
        completed.append(True)
        print("  -> on_complete callback fired")

    # Verify is_speaking works both as boolean and callable before speaking
    assert not tts_worker.is_speaking, "is_speaking should be False initially"
    assert not tts_worker.is_speaking(), "is_speaking() should be False initially"

    test_phrase = "Kairo voice synthesizer online."
    tts_worker.speak(test_phrase, on_start=on_start, on_complete=on_complete)

    # Wait up to 5 seconds for completion
    t_start = time.time()
    timeout = t_start + 5.0
    while not completed and time.time() < timeout:
        time.sleep(0.05)

    elapsed = time.time() - t_start
    print(f"  -> Playback took {elapsed:.3f} seconds to complete")
    assert started, "TTS on_start callback was not called"
    assert completed, "TTS on_complete callback was not called"
    assert elapsed > 0.8, f"Playback finished suspiciously fast ({elapsed:.3f}s), on_complete fired before speech finished!"
    print("  [OK] TTS playback completed successfully.")


def test_tts_interruption():
    print("[TEST 2/4] Testing TTS stop_speaking and queue drain...")
    interrupted_completed = []

    def on_done():
        interrupted_completed.append(True)

    # Queue multiple long utterances
    long_phrase = "This is a long sentence intended to test immediate speech interruption and queue clearing functionality in the audio thread."
    tts_worker.speak(long_phrase, on_complete=on_done)
    tts_worker.speak("Second queued utterance that should never play.", on_complete=on_done)
    tts_worker.speak("Third queued utterance that should never play.", on_complete=on_done)

    time.sleep(0.3)
    t0 = time.perf_counter()
    tts_worker.stop_speaking()
    stop_duration = time.perf_counter() - t0
    print(f"  -> stop_speaking took {stop_duration:.4f}s")

    # Queue should be completely drained
    assert tts_worker._queue.empty(), "TTS queue was not emptied by stop_speaking"
    assert not tts_worker.is_speaking(), "is_speaking() should be False after stop_speaking"
    assert not interrupted_completed, "Interrupted utterance must NOT fire on_complete callback!"
    assert stop_duration < 0.25, f"stop_speaking took too long ({stop_duration:.4f}s > 0.25s), likely hit purge timeout or race condition"
    print("  [OK] stop_speaking immediately drained queue and reset speech state.")

    # Verify subsequent utterance still works after interruption (checks _inLoop recovery)
    post_recovery_done = []
    tts_worker.speak("Recovery test.", on_complete=lambda: post_recovery_done.append(True))
    timeout = time.time() + 4.0
    while not post_recovery_done and time.time() < timeout:
        time.sleep(0.1)

    assert post_recovery_done, "TTS failed to recover after stop_speaking interrupt"
    print("  [OK] Post-interruption recovery utterance succeeded (inLoop reset confirmed).")


def test_lock_screen_signature_and_feedback():
    print("[TEST 3/4] Testing lock_screen signature and feedback...")
    sig = inspect.signature(os_control.lock_screen)
    assert "dry_run" in sig.parameters, "lock_screen must take dry_run parameter"
    assert sig.parameters["dry_run"].default is False, "dry_run must default to False"

    # Test dry_run=True to prevent locking development session during verification
    res = os_control.lock_screen(dry_run=True)
    assert res["status"] == "success"
    assert res.get("dry_run") is True
    print("  [OK] lock_screen signature verified (default False), dry_run passes.")


def test_screenshot_path_feedback():
    print("[TEST 4/4] Testing screenshot path feedback...")
    res = os_control.take_screenshot()
    assert "status" in res
    if res["status"] == "success":
        assert "path" in res, "Screenshot result must include 'path'"
        assert res["message"] == "Screenshot captured successfully.", (
            f"Message mismatch: {res['message']}"
        )
        assert os.path.exists(res["path"]), f"File at {res['path']} does not exist"
        print(f"  [OK] Screenshot message '{res['message']}' and path verified: {res['path']}")
    else:
        # On headless or locked sessions where display surface is unavailable
        assert "Display surface currently unavailable" in res["message"]
        print(f"  [OK] Screenshot display surface handled gracefully: {res['message']}")


def test_rapid_interruptions_and_concurrency():
    print("[TEST 5/5] Testing rapid interruptions, idle stop, and concurrency...")
    # 1. Idle stop_speaking
    t0 = time.perf_counter()
    tts_worker.stop_speaking()
    idle_dur = time.perf_counter() - t0
    assert idle_dur < 0.1, f"Idle stop_speaking took too long: {idle_dur:.4f}s"
    assert not tts_worker.is_speaking(), "is_speaking() should be False when idle"
    print(f"  [OK] Idle stop_speaking completed in {idle_dur*1000:.2f}ms")

    # 2. Rapid interruptions at varying deltas (0ms, 10ms, 30ms, 60ms)
    for idx, delay_ms in enumerate([0, 10, 30, 60]):
        started = []
        completed = []
        tts_worker.speak(
            f"Rapid utterance {idx} with lots of words to speak for barge-in test.",
            on_start=lambda: started.append(True),
            on_complete=lambda: completed.append(True),
        )
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)
        t_stop = time.perf_counter()
        tts_worker.stop_speaking()
        dur = time.perf_counter() - t_stop
        assert dur < 0.35, f"Rapid stop at delay {delay_ms}ms took too long: {dur:.4f}s"
        assert not tts_worker.is_speaking(), f"is_speaking() was True after stop at delay {delay_ms}ms"
        assert not completed, f"Completed callback fired despite interrupt at delay {delay_ms}ms!"
        print(f"  [OK] Rapid interrupt at {delay_ms}ms delay stopped in {dur*1000:.2f}ms")

    # 3. Clean recovery after rapid interrupts
    rec_done = []
    tts_worker.speak("Final recovery confirmation.", on_complete=lambda: rec_done.append(True))
    timeout = time.time() + 4.0
    while not rec_done and time.time() < timeout:
        time.sleep(0.05)
    assert rec_done, "TTS failed to recover cleanly after rapid interruption sequence"
    print("  [OK] Rapid interruption and recovery stress test passed cleanly.")


def test_stale_generation_no_deadlock():
    print("[TEST 6/6] Testing stale-generation dequeue path (non-reentrant lock regression)...")
    import threading
    import unittest.mock as mock

    speak_calls = []

    class _FakeStatus:
        RunningState = 1

    class _FakeVoice:
        Status = _FakeStatus()

        def Speak(self, text, flags):
            speak_calls.append((text, flags))

    def _fake_init_voice(self):
        self._voice = _FakeVoice()

    with mock.patch.object(TTSWorker, "_init_voice", _fake_init_voice):
        worker = TTSWorker()
        try:
            # Advance generation from 0 -> 1 and wait for initial idle purge pass
            worker.stop_speaking()
            assert worker._purge_done_event.wait(timeout=2.0), "Initial stop_speaking purge timed out"

            stale_started = []
            stale_completed = []

            # Simulate T1/T2 race: stale item (gen=0 < _generation=1) arrives with purge pending
            with worker._lock:
                worker._needs_hardware_purge = True
            worker._queue.put(
                (
                    "speak",
                    "stale utterance",
                    lambda: stale_started.append(True),
                    lambda: stale_completed.append(True),
                    0,
                )
            )

            # queue.join() has no timeout, so guard with a daemon helper thread
            join_thread = threading.Thread(target=worker._queue.join, daemon=True)
            join_thread.start()
            join_thread.join(timeout=2.0)

            assert not join_thread.is_alive(), "Deadlock detected in _worker_loop on stale item_gen < _generation!"
            assert worker._thread.is_alive(), "TTS worker thread exited unexpectedly on stale item"
            assert not stale_started, "Stale utterance must NOT fire on_start"
            assert not stale_completed, "Stale utterance must NOT fire on_complete"
            assert not worker.is_speaking(), "is_speaking() must remain False after stale purge"
            assert not worker._needs_hardware_purge, "_needs_hardware_purge must be cleared after stale purge"
            assert ("", SVS_FLAGS_PURGE) in speak_calls, "Expected SVS_FLAGS_PURGE call for stale item"
            assert all(text != "stale utterance" for text, _ in speak_calls), "Stale utterance must never be voiced"

            # Verify worker stays healthy and processes a subsequent fresh utterance
            fresh_done = []
            worker.speak("fresh utterance", on_complete=lambda: fresh_done.append(True))
            deadline = time.monotonic() + 2.0
            while not fresh_done and time.monotonic() < deadline:
                time.sleep(0.02)
            assert fresh_done, "TTS worker failed to process fresh utterance after stale-generation purge"
            print("  [OK] Stale-generation dequeue purged cleanly without deadlock and recovered.")
        finally:
            worker.shutdown()


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO OS Control & TTS Fixes Verification Test")
    print("==================================================")
    try:
        test_tts_playback()
        test_tts_interruption()
        test_lock_screen_signature_and_feedback()
        test_screenshot_path_feedback()
        test_rapid_interruptions_and_concurrency()
        test_stale_generation_no_deadlock()
        print("\n==================================================")
        print("  ALL VERIFICATION TESTS PASSED [OK]")
        print("==================================================")
    finally:
        tts_worker.shutdown()

