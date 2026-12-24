"""faster-whisper behind the Streamer's transcribe/detect interface."""
import time
from typing import Callable

import ctranslate2
import numpy as np
from faster_whisper import WhisperModel

from .streaming import Word


def load_whisper(size: str) -> WhisperModel:
    if ctranslate2.get_cuda_device_count() > 0:
        try:
            return WhisperModel(size, device="cuda", compute_type="float16")
        except Exception:  # CUDA present but cuBLAS/cuDNN missing: fall back quietly
            pass
    return WhisperModel(size, device="cpu", compute_type="int8")


class WhisperBackend:
    def __init__(self, model: WhisperModel, terms: list[str]):
        self.model = model
        self.terms = ", ".join(t for t in terms if t.strip()) or None

    def transcribe(self, audio: np.ndarray, language: str, prompt: str) -> list[Word]:
        initial = " ".join(p for p in (self.terms, prompt[-200:]) if p) or None
        segments, _ = self.model.transcribe(
            audio, language=language, beam_size=1, word_timestamps=True,
            initial_prompt=initial, hotwords=self.terms,
            condition_on_previous_text=False, vad_filter=False)
        return [Word(w.word, w.start, w.end) for seg in segments for w in (seg.words or [])]

    def detect(self, audio: np.ndarray) -> dict[str, float]:
        _, _, probs = self.model.detect_language(audio)
        return dict(probs)


# `small` costs about 3.5x `base` per recognition pass (measured on an Apple M2, CPU int8:
# 0.30 s vs 1.08 s for the encoder, 0.40 s vs 1.4 s for a whole pass). A pass must fit well inside
# the 1 s step, so `small` is only chosen when base's encoder pass takes under this many seconds.
SMALL_IF_BASE_UNDER = 0.15


def pick_model(load: Callable[[str], WhisperModel]) -> str:
    """"auto": the most accurate model this machine can run in real time."""
    base = load("base")
    silence = np.zeros(48000, np.float32)
    base.detect_language(silence)  # warm-up
    best = min(_timed(lambda: base.detect_language(silence)) for _ in range(3))
    return "small" if best < SMALL_IF_BASE_UNDER else "base"


def _timed(fn: Callable[[], object]) -> float:
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start
