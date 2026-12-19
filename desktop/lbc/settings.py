import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .languages import pair


@dataclass
class Settings:
    pair: list[str] = field(default_factory=lambda: ["ko", "en"])
    mode: str = "auto"  # "auto" or one of the pair's codes
    source: str = "system"  # "system" | "mic"
    model: str = "base"  # "base" | "small" | "medium"
    terms: list[str] = field(default_factory=list)
    geometry: list[int] | None = None


_CHOICES = {"source": ("system", "mic"), "model": ("base", "small", "medium")}


def default_path() -> Path:
    base = os.environ.get("APPDATA") if os.name == "nt" else None
    return Path(base or Path.home() / ".config") / "LiveBilingualCaptions" / "settings.json"


def load(path: Path) -> Settings:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(raw, dict):
        return Settings()
    s = Settings()
    for f in fields(Settings):
        value, default = raw.get(f.name), getattr(s, f.name)
        if f.name == "geometry":
            ok = isinstance(value, list) and len(value) == 4 and all(isinstance(v, int) for v in value)
        elif isinstance(default, list):
            ok = isinstance(value, list) and all(isinstance(v, str) for v in value)
        else:
            ok = isinstance(value, str) and value in _CHOICES.get(f.name, (value,))
        if ok:
            setattr(s, f.name, value)
    s.pair = [l.code for l in pair(s.pair)]
    if s.mode not in ("auto", *s.pair):
        s.mode = "auto"
    return s


def save(s: Settings, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(s), ensure_ascii=False, indent=2), encoding="utf-8")
