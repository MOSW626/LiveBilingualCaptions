"""Feed 16 kHz mono wav files through the real pipeline at real-time speed; print latencies.

usage: python scripts/probe.py [--pair ko,en] [--model base] file.wav ...
"""
import argparse
import queue
import threading
import time
import wave

import numpy as np

from lbc.streaming import Streamer, pump
from lbc.transcribe import WhisperBackend, load_whisper
from lbc.translate import M2MTranslator


def load(path):
    with wave.open(path) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1, "need 16 kHz mono"
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def run(path, backend, pair, on_final=None):
    speech = load(path)
    audio = np.concatenate([speech, np.zeros(32000, np.float32)])
    q, stop, done = queue.Queue(), threading.Event(), threading.Event()
    t0 = time.monotonic()
    stats = {}

    def on_event(ev):
        now = time.monotonic() - t0
        stats.setdefault("first", now)
        if ev.final:
            print(f"{path}: [{ev.language}] {ev.text}")
            print(f"  first partial {stats['first'] * 1000:.0f} ms after audio start, "
                  f"final {(now - len(speech) / 16000) * 1000:.0f} ms after speech end")
            if on_final:
                on_final(ev, t0)
            done.set()

    s = Streamer(backend.transcribe, backend.detect, pair)
    th = threading.Thread(target=pump, args=(q, s, on_event, stop), daemon=True)
    th.start()
    for i in range(0, len(audio), 1600):
        time.sleep(max(0.0, t0 + i / 16000 - time.monotonic()))
        q.put(audio[i:i + 1600])
    done.wait(30)
    stop.set()
    th.join()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair", default="ko,en")
    ap.add_argument("--model", default="base")
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()
    backend = WhisperBackend(load_whisper(a.model), [])
    translator = M2MTranslator()
    translator.translate("warm up.", "en", "ko")
    pair = tuple(a.pair.split(","))

    def on_final(ev, t0):
        tgt = pair[1] if ev.language == pair[0] else pair[0]
        start = time.monotonic()
        print(f"  -> [{tgt}] {translator.translate(ev.text, ev.language, tgt)} "
              f"(translation {(time.monotonic() - start) * 1000:.0f} ms)")

    for path in a.files:
        run(path, backend, pair, on_final)


if __name__ == "__main__":
    main()
