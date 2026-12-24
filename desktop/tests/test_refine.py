import time
from types import SimpleNamespace

import pytest

from lbc.refine import ClaudeRefiner, RefineError, RefineWorker, load_key, save_key


def wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


class FakeClient:
    def __init__(self, response):
        self.response, self.calls = response, []
        self.messages = self

    def with_options(self, **kw):
        return self

    def create(self, **kw):
        self.calls.append(kw)
        return self.response


def reply(text, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


def test_request_shape_and_text():
    client = FakeClient(reply(" 회의를 시작하겠습니다. "))
    out = ClaudeRefiner(client=client).refine("회의 시작할게", "Let's start the meeting.", ["원문: a\n번역: b"])
    assert out == "회의를 시작하겠습니다."
    call = client.calls[0]
    assert call["model"] == "claude-haiku-5-5" and call["thinking"] == {"type": "disabled"}
    assert "temperature" not in call  # rejected by current models
    body = call["messages"][0]["content"]
    assert "원문: a\n번역: b" in body and "이번 기계 번역: 회의 시작할게" in body


def test_refusal_and_empty_raise():
    with pytest.raises(RefineError):
        ClaudeRefiner(client=FakeClient(reply("x", stop="refusal"))).refine("d", "s", [])
    with pytest.raises(RefineError):
        ClaudeRefiner(client=FakeClient(reply("  "))).refine("d", "s", [])


def test_worker_passes_adopted_context_and_skips_unchanged():
    seen, out, errors = [], [], []

    def refine(draft, source, context):
        seen.append(list(context))
        if source == "boom":
            raise RefineError("네트워크 오류")
        return draft if source == "same" else draft + "!"

    w = RefineWorker(refine, lambda i, s, t: out.append((i, s, t)), errors.append)
    w.submit((0, 0), "one", "하나", "en")
    w.submit((0, 1), "same", "같음", "en")
    w.submit((0, 2), "boom", "쾅", "en")
    w.submit((1, 0), "둘", "two", "ko")
    w.submit((1, 1), "three", "셋", "en")
    wait_until(lambda: len(seen) == 5)
    w.stop()
    assert out == [((0, 0), "one", "하나!"), ((1, 0), "둘", "two!"), ((1, 1), "three", "셋!")]
    assert errors == ["네트워크 오류"]
    assert seen[1] == ["원문: one\n번역: 하나!"]  # adopted wording, not the draft
    assert seen[3] == []  # other source language: no shared context
    assert len(seen[4]) == 3


def test_key_roundtrip(tmp_path):
    settings = tmp_path / "cfg" / "settings.json"
    assert load_key(settings) is None
    save_key(settings, " sk-test \n")
    assert load_key(settings) == "sk-test"
    save_key(settings, "")
    assert load_key(settings) is None
