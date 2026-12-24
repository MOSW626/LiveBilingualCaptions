"""End-to-end check of system-sound capture: play a speech file through the default speaker
and require captions (and a translation) to come out of the real pipeline.

Needs a working output device (CI uses a virtual one). Exit code 0 = it worked.
usage: python scripts/e2e_system_audio.py [file.wav]
"""
import queue
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

from lbc import audio
from lbc.streaming import Streamer, pump
from lbc.transcribe import WhisperBackend, load_whisper
from lbc.translate import M2MTranslator


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent.parent / "tests/data/jfk.wav")
    with wave.open(path) as w:
        speech = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    backend = WhisperBackend(load_whisper("base"), [])
    translator = M2MTranslator()
    translator.translate("warm up.", "en", "ko")

    chunks: queue.Queue = queue.Queue()
    stop = threading.Event()
    events, level = [], [0.0]

    def on_chunk(chunk):
        level[0] = max(level[0], float(np.abs(chunk).max()) if len(chunk) else 0.0)
        chunks.put(chunk)

    stop_audio = audio.start("system", on_chunk)
    streamer = Streamer(backend.transcribe, backend.detect, ("en", "ko"))
    t0 = time.monotonic()
    th = threading.Thread(
        target=pump, args=(chunks, streamer, lambda ev: events.append((time.monotonic() - t0, ev)), stop),
        daemon=True)
    th.start()

    audio.com_init()
    import soundcard as sc

    speaker = sc.default_speaker()
    print(f"speaker: {speaker.name!r}, capturing: {audio.system_device().name!r}")
    time.sleep(1.0)
    play_start = time.monotonic() - t0
    speaker.play(speech, samplerate=16000)
    play_end = time.monotonic() - t0
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not any(ev.final for _, ev in events):
        time.sleep(0.1)
    time.sleep(1.5)  # a trailing utterance, if the speech was split in two
    stop_audio()
    stop.set()
    th.join()

    finals = [(t, ev) for t, ev in events if ev.final]
    text = " ".join(ev.text for _, ev in finals)
    print(f"peak level captured: {level[0]:.3f}")
    print(f"original: {text}")
    if events:
        print(f"first partial {events[0][0] - play_start:.2f}s after playback start")
    if finals:
        print(f"last final {finals[-1][0] - play_end:.2f}s after playback end")
        start = time.monotonic()
        print(f"translation: {translator.translate(text, 'en', 'ko')} ({time.monotonic() - start:.2f}s)")
    ok = "country" in text.lower()
    print("PASS" if ok else "FAIL: expected the word 'country' in the captions")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
