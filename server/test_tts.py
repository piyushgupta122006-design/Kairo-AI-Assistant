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

from server.core.tts import tts_worker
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
    timeout = time.time() + 5.0
    while not completed and time.time() < timeout:
        time.sleep(0.1)

    assert started, "TTS on_start callback was not called"
    assert completed, "TTS on_complete callback was not called"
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
    tts_worker.stop_speaking()

    # Queue should be completely drained
    assert tts_worker._queue.empty(), "TTS queue was not emptied by stop_speaking"
    assert not tts_worker.is_speaking(), "is_speaking() should be False after stop_speaking"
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
        assert f"Screenshot captured and saved to '{res['path']}'" == res["message"], (
            f"Message mismatch: {res['message']}"
        )
        assert os.path.exists(res["path"]), f"File at {res['path']} does not exist"
        print(f"  [OK] Screenshot message with exact path: {res['message']}")
    else:
        # On headless or locked sessions where display surface is unavailable
        assert "Display surface currently unavailable" in res["message"]
        print(f"  [OK] Screenshot display surface handled gracefully: {res['message']}")


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO OS Control & TTS Fixes Verification Test")
    print("==================================================")
    try:
        test_tts_playback()
        test_tts_interruption()
        test_lock_screen_signature_and_feedback()
        test_screenshot_path_feedback()
        print("\n==================================================")
        print("  ALL VERIFICATION TESTS PASSED [OK]")
        print("==================================================")
    finally:
        tts_worker.shutdown()

