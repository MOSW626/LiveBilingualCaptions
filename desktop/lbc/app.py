"""Entry point: wire capture → recognition → captions → translation → overlay."""
import dataclasses
import queue
import signal
import sys
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from . import audio
from .captions import CaptionState
from .languages import BY_CODE
from .overlay import Overlay
from .settings import Settings, default_path, load, save
from .streaming import Streamer, pump


class Bridge(QObject):
    """Carries results from worker threads to the UI thread."""
    event = Signal(int, object)  # generation, Event
    translated = Signal(int, object, str)  # generation, row id, text
    status = Signal(int, str)


class App:
    def __init__(self):
        self.path = default_path()
        self.settings = load(self.path)
        self.overlay = Overlay(self.settings)
        self.bridge = Bridge()
        self.state = CaptionState()
        self.gen = 0
        self.whisper: dict[str, object] = {}
        self.translator = None
        self.lock = threading.Lock()  # one start/stop sequence at a time
        self.running: dict | None = None
        self.bridge.event.connect(self._on_event)
        self.bridge.translated.connect(self._on_translated)
        self.bridge.status.connect(lambda g, t: g == self.gen and self.overlay.set_status(t))
        self.overlay.settings_changed.connect(self._on_settings)
        self.overlay.quit_requested.connect(QApplication.quit)

    def start(self):
        self.gen += 1
        self.state.clear()
        self.overlay.show_rows([])
        s, gen = self.settings, self.gen
        threading.Thread(target=self._restart, args=(s, gen), daemon=True).start()

    def _restart(self, s: Settings, gen: int):
        with self.lock:
            self._stop()
            if gen != self.gen:
                return
            try:
                self._start(s, gen)
            except Exception as e:
                self.bridge.status.emit(gen, f"시작 실패: {e}")

    def _start(self, s: Settings, gen: int):
        from .transcribe import WhisperBackend, load_whisper
        from .translate import M2MTranslator, TranslationWorker

        if s.model not in self.whisper or self.translator is None:
            self.bridge.status.emit(gen, "모델 준비 중… (첫 실행은 약 600MB를 내려받습니다)")
        if s.model not in self.whisper:
            self.whisper[s.model] = load_whisper(s.model)
        if self.translator is None:
            self.translator = M2MTranslator()
        backend = WhisperBackend(self.whisper[s.model], s.terms)
        fixed = None if s.mode == "auto" else s.mode
        streamer = Streamer(backend.transcribe, backend.detect, tuple(s.pair), fixed=fixed)
        worker = TranslationWorker(self.translator.translate,
                                   lambda rid, text: self.bridge.translated.emit(gen, rid, text))
        chunks: queue.Queue = queue.Queue()
        stop = threading.Event()
        stop_audio = audio.start(s.source, chunks.put)
        th = threading.Thread(target=pump, args=(chunks, streamer, lambda ev: self.bridge.event.emit(gen, ev), stop),
                              daemon=True)
        th.start()
        self.running = {"stop": stop, "stop_audio": stop_audio, "thread": th, "worker": worker}
        self.bridge.status.emit(gen, "")

    def _stop(self):
        r, self.running = self.running, None
        if r:
            r["stop_audio"]()
            r["stop"].set()
            r["thread"].join()
            r["worker"].stop()

    def _on_event(self, gen, ev):
        if gen != self.gen or not self.running:
            return
        pair = self.settings.pair
        tgt = pair[1] if ev.language == pair[0] else pair[0]
        for row in self.state.apply(ev.utt_id, ev.text, ev.final, BY_CODE[ev.language]):
            self.running["worker"].submit(row.id, row.original, ev.language, tgt, row.final)
        self.overlay.show_rows(self.state.rows)

    def _on_translated(self, gen, row_id, text):
        if gen == self.gen and self.state.set_translation(row_id, text):
            self.overlay.show_rows(self.state.rows)

    def _on_settings(self, new: Settings):
        self.settings = new
        save(new, self.path)
        self.start()

    def quit(self):
        save(dataclasses.replace(self.settings, geometry=self.overlay.current_geometry()), self.path)


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    qt = QApplication(sys.argv)
    qt.setApplicationName("Live Bilingual Captions")
    app = App()
    qt.aboutToQuit.connect(app.quit)
    app.overlay.show()
    app.start()
    sys.exit(qt.exec())


if __name__ == "__main__":
    main()
