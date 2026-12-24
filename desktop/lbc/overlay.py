"""Always-on-top translucent caption window with a right-click menu."""
import dataclasses
import html

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QInputDialog, QLabel, QLineEdit, QMenu, QSizeGrip, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from .captions import Row
from .languages import BY_CODE, LANGUAGES
from .settings import Settings


class Overlay(QWidget):
    settings_changed = Signal(object)  # Settings
    quit_requested = Signal()
    key_entered = Signal(str)  # Claude API key typed into the menu dialog ("" = forget it)
    open_log_requested = Signal()

    def __init__(self, settings: Settings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.settings = settings
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.label = QLabel(alignment=Qt.AlignLeft | Qt.AlignBottom, wordWrap=True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 8)
        layout.addWidget(self.label, 1)
        layout.addWidget(QSizeGrip(self), 0, Qt.AlignRight | Qt.AlignBottom)
        self._rows: list[Row] = []
        self._status = ""
        self._drag: QPoint | None = None
        self._click_through = False  # never saved: without a tray it could not be turned off
        self.tray: QSystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(_icon(), self)
            self.tray.setToolTip("Live Bilingual Captions")
            self._tray_menu = QMenu()
            self._tray_menu.aboutToShow.connect(lambda: self._populate(self._tray_menu))
            self.tray.setContextMenu(self._tray_menu)
            self.tray.show()
        if settings.geometry:
            self.setGeometry(*settings.geometry)
        else:
            screen = QGuiApplication.primaryScreen().availableGeometry()
            self.setGeometry(screen.center().x() - 320, screen.bottom() - 260, 640, 200)
        self._render()

    # --- content ---
    def show_rows(self, rows: list[Row]) -> None:
        self._rows = list(rows)
        self._render()

    def set_status(self, text: str) -> None:
        self._status = text
        self._render()

    def apply(self, settings: Settings) -> None:
        """Take settings that only change how the window looks."""
        self.settings = settings
        self._render()
        self.update()

    def _render(self) -> None:
        small, mid, big = (round(px * self.settings.font_scale) for px in (13, 17, 20))
        parts = []
        for r in self._rows:
            orig = html.escape(r.original)
            if r.translation:
                parts.append(f'<div style="color:#aaa;font-size:{small}px">{orig}</div>'
                             f'<div style="color:white;font-size:{big}px;margin-bottom:6px">'
                             f'{html.escape(r.translation)}</div>')
            else:
                parts.append(f'<div style="color:#ddd;font-size:{mid}px;margin-bottom:6px">{orig}</div>')
        if self._status or not parts:
            parts.append(f'<div style="color:#888;font-size:{small}px">'
                         f'{html.escape(self._status or "듣는 중…")}</div>')
        self.label.setText("".join(parts))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(0, 0, 0, self.settings.opacity))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 14, 14)

    # --- moving ---
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None

    def current_geometry(self) -> list[int]:
        g = self.geometry()
        return [g.x(), g.y(), g.width(), g.height()]

    # --- menu ---
    def contextMenuEvent(self, e):
        menu = QMenu(self)
        self._populate(menu)
        menu.exec(e.globalPos())

    def _populate(self, menu: QMenu) -> None:
        s = self.settings
        menu.clear()

        def choice(title, options, current, apply):
            sub = menu.addMenu(title)
            group = QActionGroup(sub)
            for value, label in options:
                act = QAction(label, sub, checkable=True, checked=(value == current))
                act.triggered.connect(lambda _=False, v=value: self._emit(apply(v)))
                group.addAction(act)
                sub.addAction(act)

        def toggle(label, checked, on_toggle):
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(checked)
            act.triggered.connect(on_toggle)

        def setter(name):
            return lambda v: dataclasses.replace(self.settings, **{name: v})

        langs = [(l.code, l.name) for l in LANGUAGES]
        choice(f"언어 1: {BY_CODE[s.pair[0]].name}", langs, s.pair[0], lambda v: self._set_lang(0, v))
        choice(f"언어 2: {BY_CODE[s.pair[1]].name}", langs, s.pair[1], lambda v: self._set_lang(1, v))
        choice("원문 언어", [("auto", "자동 판별")] + [(c, BY_CODE[c].name + "만") for c in s.pair],
               s.mode, setter("mode"))
        choice("소리", [("system", "시스템 소리"), ("mic", "마이크")], s.source, setter("source"))
        choice("인식 모델", [("auto", "자동 (PC 속도에 맞춤)"), ("base", "base (빠름)"),
                         ("small", "small (정확)"), ("medium", "medium (느림)")], s.model, setter("model"))
        choice("번역 모델", [("fast", "기본 (빠름)"), ("quality", "고품질 (느림, 1.2GB 추가)")],
               s.translation, setter("translation"))
        menu.addAction("용어집…", self._edit_terms)
        menu.addSeparator()
        toggle("번역 다듬기 (Claude, 유료 API)", s.refine, lambda on: self._emit(setter("refine")(on)))
        menu.addAction("Claude API 키…", self._edit_key)
        menu.addSeparator()
        choice("글자 크기", [(0.8, "작게"), (1.0, "보통"), (1.3, "크게"), (1.7, "아주 크게")],
               s.font_scale, setter("font_scale"))
        choice("배경", [(60, "거의 투명"), (130, "연하게"), (200, "보통"), (245, "진하게")],
               s.opacity, setter("opacity"))
        toggle("자막 기록 저장", s.log, lambda on: self._emit(setter("log")(on)))
        menu.addAction("기록 폴더 열기", self.open_log_requested.emit)
        if self.tray:  # only reachable again through the tray menu, so only offered with one
            toggle("클릭 통과 (트레이 아이콘에서 끔)", self._click_through, self.set_click_through)
        menu.addSeparator()
        menu.addAction("종료", self.quit_requested.emit)

    def set_click_through(self, on: bool) -> None:
        self._click_through = on
        self.setWindowFlag(Qt.WindowTransparentForInput, on)
        self.show()  # changing a window flag hides the window

    def _edit_key(self):
        key, ok = QInputDialog.getText(
            self, "Claude API 키", "Anthropic API 키 (비우면 저장된 키를 지웁니다).\n"
            "이 컴퓨터의 설정 폴더에만 저장됩니다:", QLineEdit.Password)
        if ok:
            self.key_entered.emit(key.strip())

    def _set_lang(self, slot: int, code: str) -> Settings:
        pair = list(self.settings.pair)
        other = 1 - slot
        if pair[other] == code:  # picking the other slot's language swaps the two
            pair[other] = pair[slot]
        pair[slot] = code
        mode = self.settings.mode if self.settings.mode in ("auto", *pair) else "auto"
        return dataclasses.replace(self.settings, pair=pair, mode=mode)

    def _edit_terms(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "용어집", "인식이 자주 틀리는 이름·용어를 한 줄에 하나씩:", "\n".join(self.settings.terms))
        if ok:
            terms = [t.strip() for t in text.splitlines() if t.strip()]
            self._emit(dataclasses.replace(self.settings, terms=terms))

    def _emit(self, new: Settings) -> None:
        if new != self.settings:
            self.settings = new
            self.settings_changed.emit(new)


def _icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(20, 20, 20))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 10, 60, 44, 10, 10)
    p.setPen(QColor("white"))
    p.setFont(QFont("Arial", 22, QFont.Bold))
    p.drawText(pix.rect(), Qt.AlignCenter, "CC")
    p.end()
    return QIcon(pix)
