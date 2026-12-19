"""Audio capture via `soundcard`: system sound (WASAPI loopback / PulseAudio-PipeWire monitor) or mic."""
import os
import threading
from typing import Callable

import numpy as np

SR = 16000


def start(source: str, on_chunk: Callable[[np.ndarray], None]) -> Callable[[], None]:
    """Start capturing 0.1 s mono float32 chunks at 16 kHz. Raises if the source is unavailable.
    Returns a function that stops capture."""
    import soundcard as sc

    if source == "system":
        try:
            device = sc.get_microphone(sc.default_speaker().name, include_loopback=True)
        except Exception as e:
            raise RuntimeError("이 시스템에서는 시스템 소리를 받을 수 없습니다. 마이크로 바꿔 보세요.") from e
    else:
        device = sc.default_microphone()
    stop = threading.Event()

    def loop():
        if os.name == "nt":  # soundcard's WASAPI calls need COM on this thread
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)
        with device.recorder(samplerate=SR) as rec:
            while not stop.is_set():
                data = rec.record(numframes=SR // 10)
                on_chunk((data.mean(axis=1) if data.ndim > 1 else data).astype(np.float32))

    threading.Thread(target=loop, daemon=True).start()
    return stop.set
