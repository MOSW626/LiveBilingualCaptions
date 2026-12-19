"""Always-on-top translucent caption window with a right-click menu."""
import dataclasses
import html

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QInputDialog, QLabel, QMenu, QSizeGrip, QVBoxLayout, QWidget

from .captions import Row
from .languages import BY_CODE, LANGUAGES
from .settings import Settings


class Overlay(QWidget):
    settings_changed = Signal(object)  # Settings
    quit_requested = Signal()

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

    def _render(self) -> None:
        parts = []
        for r in self._rows:
            orig = html.escape(r.original)
            if r.translation:
                parts.append(f'<div style="color:#aaa;font-size:13px">{orig}</div>'
                             f'<div style="color:white;font-size:20px;margin-bottom:6px">'
                             f'{html.escape(r.translation)}</div>')
            else:
                parts.append(f'<div style="color:#ddd;font-size:17px;margin-bottom:6px">{orig}</div>')
        if self._status or not parts:
            parts.append(f'<div style="color:#888;font-size:13px">'
                         f'{html.escape(self._status or "듣는 중…")}</div>')
        self.label.setText("".join(parts))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(0, 0, 0, 170))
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
        s = self.settings
        menu = QMenu(self)

        def choice(title, options, current, apply):
            sub = menu.addMenu(title)
            group = QActionGroup(sub)
            for value, label in options:
                act = QAction(label, sub, checkable=True, checked=(value == current))
                act.triggered.connect(lambda _=False, v=value: self._emit(apply(v)))
                group.addAction(act)
                sub.addAction(act)

        langs = [(l.code, l.name) for l in LANGUAGES]
        choice(f"언어 1: {BY_CODE[s.pair[0]].name}", langs, s.pair[0], lambda v: self._set_lang(0, v))
        choice(f"언어 2: {BY_CODE[s.pair[1]].name}", langs, s.pair[1], lambda v: self._set_lang(1, v))
        choice("원문 언어", [("auto", "자동 판별")] + [(c, BY_CODE[c].name + "만") for c in s.pair],
               s.mode, lambda v: dataclasses.replace(s, mode=v))
        choice("소리", [("system", "시스템 소리"), ("mic", "마이크")], s.source,
               lambda v: dataclasses.replace(s, source=v))
        choice("인식 모델", [("base", "base (빠름)"), ("small", "small (정확)"), ("medium", "medium (느림)")],
               s.model, lambda v: dataclasses.replace(s, model=v))
        menu.addAction("용어집…", self._edit_terms)
        menu.addSeparator()
        menu.addAction("종료", self.quit_requested.emit)
        menu.exec(e.globalPos())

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
