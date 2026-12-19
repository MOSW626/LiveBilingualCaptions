"""Languages both Whisper and M2M100 know, under the same code."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    full_width: bool = False


LANGUAGES = [
    Language("ko", "한국어", True), Language("en", "English"), Language("ja", "日本語", True),
    Language("zh", "中文", True), Language("es", "Español"), Language("fr", "Français"),
    Language("de", "Deutsch"), Language("it", "Italiano"), Language("pt", "Português"),
    Language("hi", "हिन्दी"), Language("ru", "Русский"), Language("uk", "Українська"),
    Language("ar", "العربية"), Language("he", "עברית"), Language("th", "ไทย"),
    Language("vi", "Tiếng Việt"), Language("id", "Bahasa Indonesia"), Language("ms", "Bahasa Melayu"),
    Language("tr", "Türkçe"), Language("nl", "Nederlands"), Language("pl", "Polski"),
    Language("sv", "Svenska"), Language("da", "Dansk"), Language("no", "Norsk"), Language("fi", "Suomi"),
]
BY_CODE = {l.code: l for l in LANGUAGES}
DEFAULT_PAIR = ("ko", "en")


def pair(codes) -> tuple[Language, Language]:
    codes = list(codes or [])
    if len(codes) == 2 and codes[0] != codes[1] and all(c in BY_CODE for c in codes):
        return BY_CODE[codes[0]], BY_CODE[codes[1]]
    return BY_CODE[DEFAULT_PAIR[0]], BY_CODE[DEFAULT_PAIR[1]]
