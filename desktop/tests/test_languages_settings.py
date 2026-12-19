from lbc.languages import BY_CODE, LANGUAGES, pair
from lbc.settings import Settings, load, save


def test_25_languages_and_default_pair():
    assert len(LANGUAGES) == 25 and BY_CODE["ko"].full_width and not BY_CODE["en"].full_width
    assert [l.code for l in pair(["ja", "ko"])] == ["ja", "ko"]
    assert [l.code for l in pair(["ko", "ko"])] == ["ko", "en"]
    assert [l.code for l in pair(["xx", "en"])] == ["ko", "en"]


def test_settings_roundtrip_and_garbage(tmp_path):
    p = tmp_path / "s.json"
    assert load(p) == Settings()
    s = Settings(pair=["ja", "en"], mode="ja", terms=["Kubernetes"])
    save(s, p)
    assert load(p) == s
    p.write_text("{not json")
    assert load(p) == Settings()
    p.write_text('{"pair": ["ja","en"], "mode": "ko", "zzz": 1, "terms": "x"}')
    got = load(p)
    assert got.pair == ["ja", "en"] and got.mode == "auto" and got.terms == []
