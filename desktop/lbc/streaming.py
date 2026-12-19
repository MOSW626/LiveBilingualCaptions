"""Streaming recognition on top of a non-streaming recognizer (Whisper).

Every `step` seconds of new audio the whole open buffer is recognized again. Words two
consecutive passes agree on are committed (LocalAgreement-2); the rest is shown as tentative.
`silence_end` seconds of quiet closes the utterance. Pure logic: the recognizer and the
language detector are injected, so tests run without a model.
"""
import queue
import re
import threading
from dataclasses import dataclass
from typing import Callable

import numpy as np


@dataclass(frozen=True)
class Word:
    text: str  # as the recognizer gives it, leading space included for spaced scripts
    start: float  # seconds from buffer start
    end: float


@dataclass(frozen=True)
class Event:
    utt_id: int
    text: str  # the utterance's whole text so far
    final: bool
    language: str


def _norm(w: Word) -> str:
    return re.sub(r"^\W+|\W+$", "", w.text.strip().lower())


def _rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(a * a))) if len(a) else 0.0


class Streamer:
    def __init__(self, transcribe: Callable, detect: Callable, pair: tuple[str, str],
                 fixed: str | None = None, sr: int = 16000, step: float = 1.0,
                 max_buffer: float = 15.0, silence_end: float = 0.8, silence_rms: float = 0.008):
        self.transcribe, self.detect, self.pair, self.fixed = transcribe, detect, pair, fixed
        self.sr, self.step, self.max_buffer = sr, step, max_buffer
        self.silence_end, self.silence_rms = silence_end, silence_rms  # calibration knobs
        self.utt_id = 0
        self._reset()

    def _reset(self):
        self.buf = np.zeros(0, np.float32)
        self.new = 0
        self.open = False
        self.lang = self.fixed
        self.redetected = self.fixed is not None
        self.frozen: list[str] = []  # committed words already cut out of the buffer
        self.committed: list[Word] = []
        self.prev: list[Word] = []  # last pass's uncommitted words
        self.trimmed = 0.0  # seconds cut from the front of this utterance

    def _text(self, tail: list[Word]) -> str:
        return "".join(self.frozen + [w.text for w in self.committed + tail]).strip()

    def _pick(self) -> str:
        probs = self.detect(self.buf)
        return max(self.pair, key=lambda c: probs.get(c, 0.0))

    def _uncommitted(self, hyp: list[Word]) -> list[Word]:
        cut = self.committed[-1].end if self.committed else 0.0
        return [w for w in hyp if w.end > cut + 0.05]

    def _recognize(self) -> list[Word]:
        if self.lang is None:
            self.lang = self._pick()
        prompt = "".join(self.frozen).strip()  # only text already cut out of the buffer
        return self._uncommitted(self.transcribe(self.buf, self.lang, prompt))

    def push(self, chunk: np.ndarray, recognize: bool = True) -> list[Event]:
        """`recognize=False` while more audio is already waiting: catch up instead of
        recognizing every stale step (each pass costs a full Whisper encoder run)."""
        self.buf = np.concatenate([self.buf, chunk.astype(np.float32)])
        self.new += len(chunk)
        if _rms(chunk) >= self.silence_rms:
            self.open = True
        if not self.open:  # keep 0.5 s pre-roll only; never send silence to Whisper
            self.buf = self.buf[-self.sr // 2:]
            self.new = 0
            return []
        quiet = int(self.silence_end * self.sr)
        if len(self.buf) >= quiet and _rms(self.buf[-quiet:]) < self.silence_rms:
            return [self._finish()]
        if not recognize or self.new < self.step * self.sr:
            return []
        self.new = 0
        return [self._advance()]

    def flush(self) -> list[Event]:
        return [self._finish()] if self.open else []

    def _advance(self) -> Event:
        cur = self._recognize()
        n = 0
        while n < min(len(cur), len(self.prev)) and _norm(cur[n]) == _norm(self.prev[n]):
            n += 1
        first_commit = n and not self.committed
        self.committed += cur[:n]
        self.prev = cur[n:]
        if first_commit and not self.redetected:
            self.redetected = True
            lang = self._pick()
            if lang != self.lang:  # first second guessed wrong: start over in the other language
                self.lang, self.committed, self.prev = lang, [], []
                self.prev = self._recognize()
        if len(self.buf) > self.max_buffer * self.sr:
            self._trim()
        return Event(self.utt_id, self._text(self.prev), False, self.lang)

    def _trim(self):
        if not self.committed:  # nothing agreed in 15 s: force the tentative words through
            self.committed, self.prev = self.prev, []
        if not self.committed:
            return
        cut = self.committed[-1].end
        self.frozen += [w.text for w in self.committed]
        self.committed = []
        self.prev = [Word(w.text, w.start - cut, w.end - cut) for w in self.prev if w.start >= cut]
        self.buf = self.buf[int(cut * self.sr):]
        self.trimmed += cut

    def _finish(self) -> Event:
        tail = self._recognize()
        ev = Event(self.utt_id, self._text(tail), True, self.lang)
        self.utt_id += 1
        self._reset()
        return ev


def pump(chunks: "queue.Queue[np.ndarray]", streamer: Streamer, on_event: Callable[[Event], None],
         stop: threading.Event) -> None:
    """Recognition loop: run on its own thread, fed by the capture thread."""
    while not stop.is_set():
        try:
            chunk = chunks.get(timeout=0.2)
        except queue.Empty:
            continue
        for ev in streamer.push(chunk, recognize=chunks.empty()):
            on_event(ev)
    for ev in streamer.flush():
        on_event(ev)
