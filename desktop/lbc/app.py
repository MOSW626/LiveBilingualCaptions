"""Entry point: wire capture → recognition → captions → translation → overlay."""
import dataclasses
import queue
import signal
import sys
import threading
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication

from . import audio, refine
from .captions import CaptionLog, CaptionState, default_log_dir
from .languages import BY_CODE
from .overlay import Overlay
from .settings import PIPELINE_FIELDS, Settings, default_path, load, save
from .streaming import Streamer, pump


class Bridge(QObject):
    """Carries results from worker threads to the UI thread."""
    event = Signal(int, object)  # generation, Event
    translated = Signal(int, object, str, str)  # generation, row id, source text, translation
    refined = Signal(int, object, str, str)
    status = Signal(int, str)
    notice = Signal(str)  # not tied to a pipeline generation


class App:
    def __init__(self):
        self.path = default_path()
        self.settings = load(self.path)
        self.overlay = Overlay(self.settings)
        self.bridge = Bridge()
        self.state = CaptionState(on_evict=self._evicted)
        self.log: CaptionLog | None = None
        self.refiner: refine.RefineWorker | None = None
        self.refined: set = set()
        self.gen = 0
        self.whisper: dict[str, object] = {}
        self.translators: dict[str, object] = {}
        self.lock = threading.Lock()  # one start/stop sequence at a time
        self.running: dict | None = None
        self.bridge.event.connect(self._on_event)
        self.bridge.translated.connect(self._on_translated)
        self.bridge.refined.connect(self._on_refined)
        self.bridge.status.connect(lambda g, t: g == self.gen and self.overlay.set_status(t))
        self.bridge.notice.connect(self.overlay.set_status)
        self.overlay.settings_changed.connect(self._on_settings)
        self.overlay.quit_requested.connect(QApplication.quit)
        self.overlay.key_entered.connect(self._on_key)
        self.overlay.open_log_requested.connect(self._open_log_dir)
        self._apply_extras()

    # --- pipeline ---
    def start(self):
        self.gen += 1
        self.state.clear()
        self.refined.clear()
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
        from .transcribe import WhisperBackend, load_whisper, pick_model
        from .translate import M2MTranslator, TranslationWorker

        def whisper(size):
            if size not in self.whisper:
                self.bridge.status.emit(gen, f"인식 모델({size}) 준비 중… 처음엔 내려받느라 몇 분 걸립니다")
                self.whisper[size] = load_whisper(size)
            return self.whisper[size]

        size = pick_model(whisper) if s.model == "auto" else s.model
        model = whisper(size)
        if s.translation not in self.translators:
            self.bridge.status.emit(gen, "번역 모델 준비 중… 처음엔 내려받느라 몇 분 걸립니다")
            self.translators[s.translation] = M2MTranslator(s.translation)
        backend = WhisperBackend(model, s.terms)
        fixed = None if s.mode == "auto" else s.mode
        streamer = Streamer(backend.transcribe, backend.detect, tuple(s.pair), fixed=fixed)
        worker = TranslationWorker(self.translators[s.translation].translate,
                                   lambda rid, src, text: self.bridge.translated.emit(gen, rid, src, text))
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

    # --- results (UI thread) ---
    def _on_event(self, gen, ev):
        running = self.running
        if gen != self.gen or not running:
            return
        pair = self.settings.pair
        tgt = pair[1] if ev.language == pair[0] else pair[0]
        for row in self.state.apply(ev.utt_id, ev.text, ev.final, BY_CODE[ev.language]):
            row.lang = ev.language
            running["worker"].submit(row.id, row.original, ev.language, tgt, row.final)
            self._maybe_refine(row)
        self.overlay.show_rows(self.state.rows)

    def _on_translated(self, gen, row_id, source, text):
        if gen == self.gen and self.state.set_translation(row_id, text, source):
            self._maybe_refine(self.state.get(row_id))
            self.overlay.show_rows(self.state.rows)

    def _maybe_refine(self, row):
        """A finished line whose machine translation is in: hand it to the polisher, once."""
        if (self.refiner and row.final and row.translation and row.translation_of == row.original
                and (self.gen, row.id) not in self.refined):
            self.refined.add((self.gen, row.id))
            gen = self.gen
            self.refiner.submit((gen, row.id), row.original, row.translation, row.lang)

    def _on_refined(self, gen, row_id, source, text):
        if gen == self.gen and self.state.set_translation(row_id, text, source):
            self.overlay.show_rows(self.state.rows)

    def _evicted(self, row):
        if self.log:
            self.log.append(row)

    # --- settings ---
    def _on_settings(self, new: Settings):
        old, self.settings = self.settings, new
        save(new, self.path)
        self.overlay.apply(new)
        self._apply_extras()
        if any(getattr(old, f) != getattr(new, f) for f in PIPELINE_FIELDS):
            self.start()

    def _apply_extras(self):
        """Things that follow settings but are not part of the recognition pipeline."""
        s = self.settings
        if s.log and not self.log:
            self.log = CaptionLog(default_log_dir())
        elif not s.log:
            self.log = None
        if self.refiner:
            self.refiner.stop()
            self.refiner = None
        if s.refine:
            try:
                client = refine.ClaudeRefiner(refine.load_key(self.path))
            except Exception:
                self.overlay.set_status("번역 다듬기: 메뉴의 'Claude API 키…'에서 키를 넣어 주세요")
                return
            self.refiner = refine.RefineWorker(
                client.refine,
                lambda rid, src, text: self.bridge.refined.emit(rid[0], rid[1], src, text),
                lambda msg: self.bridge.notice.emit(f"번역 다듬기 실패: {msg}"))

    def _on_key(self, key: str):
        refine.save_key(self.path, key)
        self._apply_extras()

    def _open_log_dir(self):
        default_log_dir().mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(default_log_dir())))

    def quit(self):
        self.gen += 1  # nothing still in flight may touch the UI
        with self.lock:
            self._stop()
        self.state.clear()  # the lines still on screen go to the log
        save(dataclasses.replace(self.settings, geometry=self.overlay.current_geometry()), self.path)


def selftest(wav: str) -> int:
    """Run a wav file through recognition + translation without audio devices or a window.
    Proves an install (or a frozen build) has every native piece. Exit code 0 = captions came out."""
    import wave

    import numpy as np

    from .transcribe import WhisperBackend, load_whisper
    from .translate import M2MTranslator

    with wave.open(wav) as w:
        audio_data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    backend = WhisperBackend(load_whisper("base"), [])
    streamer = Streamer(backend.transcribe, backend.detect, ("en", "ko"))
    finals = []
    padded = np.concatenate([audio_data, np.zeros(32000, np.float32)])
    for i in range(0, len(padded), 16000):  # 1 s pushes: one recognition pass each
        finals += [ev for ev in streamer.push(padded[i:i + 16000]) if ev.final]
    finals += [ev for ev in streamer.flush() if ev.final]
    text = " ".join(ev.text for ev in finals)
    start = time.monotonic()
    translation = M2MTranslator().translate(text, "en", "ko") if text else ""
    print(f"original: {text}\ntranslation: {translation}\n(translation {time.monotonic() - start:.2f}s)")
    return 0 if text.strip() and translation.strip() else 1


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2]))
    qt = QApplication(sys.argv)
    for sig in (signal.SIGINT, signal.SIGTERM):  # quit cleanly so the log and settings are saved
        signal.signal(sig, lambda *_: QApplication.quit())
    wake = QTimer()
    wake.start(200)
    wake.timeout.connect(lambda: None)  # lets Python run the signal handlers while Qt's loop spins
    qt.setApplicationName("Live Bilingual Captions")
    qt.setQuitOnLastWindowClosed(False)
    app = App()
    qt.aboutToQuit.connect(app.quit)
    app.overlay.show()
    app.start()
    sys.exit(qt.exec())


if __name__ == "__main__":
    main()
