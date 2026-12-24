"""Caption rows: one utterance's cumulative text split into sentence rows.

Port of the macOS CaptionSegmenter/CaptionState rules. `segment` is stateless and greedy
left-to-right, so as an utterance grows the rows already cut come out the same, and a row id
(utterance, sentence index) stays bound to the same sentence.
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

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
    translation_of: str = ""  # the original text `translation` was made from
    lang: str = ""  # language of `original`
    at: datetime = field(default_factory=datetime.now)  # when the row first appeared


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
    def __init__(self, max_rows: int = 3, on_evict: Callable[[Row], None] | None = None):
        self.max_rows = max_rows
        self.on_evict = on_evict or (lambda row: None)
        self._rows: dict[tuple[int, int], Row] = {}
        self._floor = (-1, -1)  # newest id that already scrolled away; it must not come back

    @property
    def rows(self) -> list[Row]:
        return list(self._rows.values())

    def apply(self, utt_id: int, text: str, final: bool, lang: Language) -> list[Row]:
        changed = []
        for idx, seg in enumerate(segment(text, final, cap_for(lang))):
            key = (utt_id, idx)
            if key <= self._floor:
                continue
            row = self._rows.get(key)
            if row is None:
                row = self._rows[key] = Row(key, seg.text, seg.complete)
                changed.append(row)
            elif (row.original, row.final) != (seg.text, seg.complete):
                row.original, row.final = seg.text, seg.complete
                changed.append(row)
        ordered = sorted(self._rows.items())
        gone, kept = ordered[:-self.max_rows], ordered[-self.max_rows:]
        self._rows = dict(kept)
        for key, row in gone:
            self._floor = key
            self.on_evict(row)
        return [r for r in changed if r.id in self._rows]

    def set_translation(self, row_id: tuple[int, int], text: str, source: str | None = None) -> bool:
        """`source` is the original the translation was made from; a row that has changed
        since (or has scrolled away) ignores it."""
        row = self._rows.get(row_id)
        if row is None or (source is not None and row.original != source):
            return False
        row.translation, row.translation_of = text, row.original
        return True

    def get(self, row_id: tuple[int, int]) -> Row | None:
        return self._rows.get(row_id)

    def clear(self) -> None:
        """Start over (utterance ids restart with the pipeline). Rows still on screen leave too."""
        for row in self._rows.values():
            self.on_evict(row)
        self._rows.clear()
        self._floor = (-1, -1)


def default_log_dir() -> Path:
    return Path.home() / "Documents" / "LiveBilingualCaptions"


class CaptionLog:
    """Appends captions to one text file per session, as they scroll off the screen (by then the
    original and its translation are settled). A failing log never stops the captions."""

    def __init__(self, directory: Path, now: Callable[[], datetime] = datetime.now):
        self.directory, self.now = Path(directory), now
        self.path: Path | None = None
        self.failed = False

    def append(self, row: Row) -> None:
        if self.failed or not row.original.strip():
            return
        line = f"[{row.at:%H:%M:%S}] {row.original.strip()}\n"
        if row.translation.strip():
            line += f"           {row.translation.strip()}\n"
        try:
            if self.path is None:  # created on the first caption, so silent sessions leave no file
                self.directory.mkdir(parents=True, exist_ok=True)
                self.path = self.directory / f"{self.now():%Y-%m-%d %H-%M-%S}.txt"
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            self.failed = True
