"""Caption rows: one utterance's cumulative text split into sentence rows.

Port of the macOS CaptionSegmenter/CaptionState rules. `segment` is stateless and greedy
left-to-right, so as an utterance grows the rows already cut come out the same, and a row id
(utterance, sentence index) stays bound to the same sentence.
"""
from dataclasses import dataclass

from .languages import Language

_TERMINAL = set(".?!。？！")


@dataclass(frozen=True)
class Segment:
    text: str
    complete: bool


@dataclass
class Row:
    id: tuple[int, int]
    original: str
    final: bool
    translation: str = ""


def cap_for(lang: Language) -> int:
    return 40 if lang.full_width else 80


def segment(text: str, final: bool, cap: int) -> list[Segment]:
    out: list[Segment] = []
    start, i, n = 0, 0, len(text)
    while i < n:
        if text[i] in _TERMINAL:
            while i + 1 < n and text[i + 1] in _TERMINAL:
                i += 1
            out.append(text[start:i + 1])
            start = i = i + 1
            continue
        if i - start >= cap:  # safety net: no punctuation for `cap` chars
            space = text.rfind(" ", start, i)
            cut = space if space > start else i
            out.append(text[start:cut])
            start = i = cut
            continue
        i += 1
    tail = text[start:]
    segs = [Segment(t.strip(), True) for t in out if t.strip()]
    if tail.strip():
        segs.append(Segment(tail.strip(), final))
    return segs


class CaptionState:
    def __init__(self, max_rows: int = 3):
        self.max_rows = max_rows
        self._rows: dict[tuple[int, int], Row] = {}

    @property
    def rows(self) -> list[Row]:
        return list(self._rows.values())

    def apply(self, utt_id: int, text: str, final: bool, lang: Language) -> list[Row]:
        changed = []
        for idx, seg in enumerate(segment(text, final, cap_for(lang))):
            key = (utt_id, idx)
            row = self._rows.get(key)
            if row is None:
                row = self._rows[key] = Row(key, seg.text, seg.complete)
                changed.append(row)
            elif (row.original, row.final) != (seg.text, seg.complete):
                row.original, row.final = seg.text, seg.complete
                changed.append(row)
        self._rows = dict(sorted(self._rows.items())[-self.max_rows:])
        return [r for r in changed if r.id in self._rows]

    def set_translation(self, row_id: tuple[int, int], text: str) -> bool:
        row = self._rows.get(row_id)
        if row is None:
            return False
        row.translation = text
        return True

    def clear(self) -> None:
        self._rows.clear()
