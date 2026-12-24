import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lbc.captions import Row  # noqa: E402
from lbc.overlay import Overlay  # noqa: E402
from lbc.settings import Settings  # noqa: E402

qt = QApplication.instance() or QApplication([])


def test_picking_other_slots_language_swaps_and_keeps_mode_valid():
    o = Overlay(Settings(pair=["ko", "en"], mode="ko"))
    s = o._set_lang(0, "en")
    assert s.pair == ["en", "ko"] and s.mode == "ko"
    s = o._set_lang(1, "ja")
    assert s.pair == ["ko", "ja"] and s.mode == "ko"
    o.settings = Settings(pair=["ko", "en"], mode="en")
    assert o._set_lang(1, "ja").mode == "auto"


def test_render_escapes_and_shows_translation():
    o = Overlay(Settings())
    o.show_rows([Row((0, 0), "<b>hi</b>", True, "안녕")])
    assert "&lt;b&gt;hi" in o.label.text() and "안녕" in o.label.text()


def test_menu_builds_and_look_settings_apply():
    from PySide6.QtWidgets import QMenu

    o = Overlay(Settings())
    menu = QMenu()
    o._populate(menu)
    titles = [a.text() for a in menu.actions()]
    assert "종료" in titles and any("글자 크기" in t for t in titles)
    o.show_rows([Row((0, 0), "hi", True, "안녕")])
    assert "font-size:20px" in o.label.text()
    o.apply(Settings(font_scale=1.7))
    assert "font-size:34px" in o.label.text()
