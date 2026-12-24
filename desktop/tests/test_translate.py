import time

from lbc.translate import TranslationWorker


def wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    raise AssertionError("timed out")


def upper(text, src, tgt):
    return text.upper()


def test_final_immediate_partial_debounced():
    out = []
    w = TranslationWorker(upper, lambda i, s, t: out.append((i, t)), debounce=0.3)
    w.submit((0, 0), "a", "en", "ko", False)
    w.submit((0, 0), "ab", "en", "ko", False)
    time.sleep(0.1)
    assert out == []
    w.submit((0, 1), "c", "en", "ko", True)
    wait_until(lambda: ((0, 1), "C") in out)
    assert ((0, 0), "AB") not in out  # still inside its debounce window
    wait_until(lambda: ((0, 0), "AB") in out)
    assert ((0, 0), "A") not in out
    w.stop()


def test_stale_result_dropped():
    out = []

    def slow(text, src, tgt):
        if text == "old":
            time.sleep(0.5)
        return text.upper()

    w = TranslationWorker(slow, lambda i, s, t: out.append((i, t)), debounce=0.0)
    w.submit((0, 0), "old", "en", "ko", True)
    time.sleep(0.1)
    w.submit((0, 0), "new", "en", "ko", True)
    wait_until(lambda: ((0, 0), "NEW") in out)
    time.sleep(0.6)
    assert ((0, 0), "OLD") not in out
    w.stop()


def test_same_text_not_retranslated():
    calls = []
    w = TranslationWorker(lambda t, s, g: calls.append(t) or t, lambda i, s, t: None, debounce=0.0)
    w.submit((0, 0), "x", "en", "ko", False)
    wait_until(lambda: calls == ["x"])
    w.submit((0, 0), "x", "en", "ko", True)
    time.sleep(0.2)
    assert calls == ["x"]
    w.stop()
