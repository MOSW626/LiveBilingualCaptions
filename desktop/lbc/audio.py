"""Audio capture via `soundcard`: system sound (WASAPI loopback / PulseAudio-PipeWire monitor) or mic."""
import os
import sys
import threading
from typing import Callable

import numpy as np

SR = 16000


def com_init() -> None:
    """Windows: soundcard's WASAPI calls need COM on every thread that makes them.

    soundcard initializes COM itself, but only once, on whichever thread imports it first, and it
    treats "already initialized" as an error. So: import it first, then initialize this thread
    (a no-op that returns S_FALSE on the importing thread)."""
    import soundcard  # noqa: F401

    if os.name == "nt":
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None, 0)


def system_device():
    """The recording side of whatever the default speaker is playing."""
    import soundcard as sc

    speaker = sc.default_speaker()
    # PulseAudio/PipeWire: every sink has a source called "<sink>.monitor". Asking by that exact id
    # matters: matching by name can return a real microphone that shares the speaker's name.
    wanted = f"{speaker.id}.monitor" if sys.platform.startswith("linux") else speaker.id
    return sc.get_microphone(wanted, include_loopback=True)


def start(source: str, on_chunk: Callable[[np.ndarray], None]) -> Callable[[], None]:
    """Start capturing 0.1 s mono float32 chunks at 16 kHz. Raises if the source is unavailable.
    Returns a function that stops capture."""
    stop, ready = threading.Event(), threading.Event()
    failure: list[Exception] = []

    def loop():
        try:  # device lookup and recording stay on this one thread (COM is per thread)
            com_init()
            import soundcard as sc

            device = system_device() if source == "system" else sc.default_microphone()
            with device.recorder(samplerate=SR) as rec:
                ready.set()
                while not stop.is_set():
                    data = rec.record(numframes=SR // 10)
                    on_chunk((data.mean(axis=1) if data.ndim > 1 else data).astype(np.float32))
        except Exception as e:
            failure.append(e)
            ready.set()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()

    def stop_capture():  # wait for the recorder to close: exiting mid-recording crashes CoreAudio
        stop.set()
        thread.join(3)

    if not ready.wait(10) or (failure and not stop.is_set()):
        stop.set()
        hint = ("이 시스템에서는 시스템 소리를 받을 수 없습니다. 마이크로 바꿔 보세요."
                if source == "system" else "마이크를 열 수 없습니다.")
        detail = f" ({failure[0]})" if failure else ""
        raise RuntimeError(hint + detail)
    return stop_capture
