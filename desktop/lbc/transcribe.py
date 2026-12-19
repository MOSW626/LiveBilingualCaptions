"""faster-whisper behind the Streamer's transcribe/detect interface."""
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
