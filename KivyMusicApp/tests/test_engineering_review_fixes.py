"""Regression tests for Phase 1 of the engineering review remediation."""
import os
import re
import sys

os.environ["KIVY_HEADLESS"] = "1"
os.environ["KIVY_NO_ARGS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from kivy.clock import Clock

from services.audio_engine import AudioEngine
from services.recommendation_scoring import canonical_track_key
from utils.text_normalization import normalize_text, titles_match


def test_unicode_matching():
    assert normalize_text("तुम ही हो") == "तुमहीहो"
    assert normalize_text("Maati - MC Square") == "maatimcsquare"
    assert titles_match("तुम ही हो", "तुम ही हो (Live)") is True
    assert titles_match("तुम ही हो", "Gehraiyaan") is False
    assert titles_match("", "") is False
    assert titles_match("!!!", "???") is False
    key_a = canonical_track_key({"title": "तुम ही हो", "artist": "अरिजीत"})
    key_b = canonical_track_key({"title": "Gehraiyaan", "artist": "Arijit Singh"})
    assert key_a != key_b
    print("[PASS] Unicode-safe provider matching and canonical dedupe keys")


def test_stale_playback_callback_suppression():
    engine = AudioEngine()
    calls = []

    cancelled = engine.cancel_event
    cancelled.set()
    engine._schedule_if_current(cancelled, lambda: calls.append("stale"))
    Clock.tick()
    assert calls == [], calls

    fresh = __import__("threading").Event()
    engine._schedule_if_current(fresh, lambda: calls.append("current"))
    Clock.tick()
    assert calls == ["current"], calls
    print("[PASS] Stale playback callbacks suppressed at execution time")


def test_teardown_lock_and_tls_source_checks():
    src = open(os.path.join(ROOT, "services", "audio_engine.py"), encoding="utf-8").read()
    # The old deadlock pattern was a lock block containing cleanup_player().
    assert "with self.lock:\n            self.cancel_event.set()\n            self.cleanup_player()" not in src
    extractor = open(os.path.join(ROOT, "services", "youtube_extractor.py"), encoding="utf-8").read()
    assert '"nocheckcertificate": True' not in extractor
    print("[PASS] No teardown-under-lock and TLS verification enabled")


if __name__ == "__main__":
    test_unicode_matching()
    test_stale_playback_callback_suppression()
    test_teardown_lock_and_tls_source_checks()
    print("ALL ENGINEERING REVIEW FIX TESTS PASSED")
