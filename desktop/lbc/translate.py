"""Translation: M2M100 (MIT, 100 languages, direct between any pair) + a per-row worker."""
import os
import threading
import time
from typing import Callable

RowId = tuple[int, int]
M2M_REPOS = {"fast": "jncraton/m2m100_418M-ct2-int8",  # 467 MB
             "quality": "jncraton/m2m100_1.2B-ct2-int8"}  # 1.2 GB, better wording, about 3x slower


class M2MTranslator:
    def __init__(self, kind: str = "fast"):
        import ctranslate2
        import sentencepiece
        from huggingface_hub import snapshot_download

        path = snapshot_download(M2M_REPOS[kind])
        self.model = ctranslate2.Translator(path, device="cpu", compute_type="int8")
        self.sp = sentencepiece.SentencePieceProcessor(
            model_file=os.path.join(path, "sentencepiece.bpe.model"))
        self.lock = threading.Lock()

    def translate(self, text: str, src: str, tgt: str) -> str:
        tokens = [f"__{src}__"] + self.sp.encode(text, out_type=str) + ["</s>"]
        with self.lock:
            result = self.model.translate_batch(
                [tokens], target_prefix=[[f"__{tgt}__"]], beam_size=2, max_decoding_length=256)
        return self.sp.decode(result[0].hypotheses[0][1:])


class TranslationWorker:
    """One background thread. Final rows go first; a partial row waits until it has been
    quiet for `debounce` seconds. A newer submit for the same row voids any older result."""

    def __init__(self, translate: Callable[[str, str, str], str],
                 on_result: Callable[[RowId, str, str], None], debounce: float = 0.3):
        self.translate, self.on_result, self.debounce = translate, on_result, debounce
        self.cond = threading.Condition()
        self.pending: dict[RowId, tuple[float, int, str, str, str]] = {}
        self.ticket: dict[RowId, int] = {}
        self.done: dict[RowId, str] = {}
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, row_id: RowId, text: str, src: str, tgt: str, final: bool) -> None:
        with self.cond:
            if self.done.get(row_id) == text:
                return
            self.ticket[row_id] = self.ticket.get(row_id, 0) + 1
            due = time.monotonic() + (0.0 if final else self.debounce)
            self.pending[row_id] = (due, self.ticket[row_id], text, src, tgt)
            self.cond.notify()

    def stop(self) -> None:
        with self.cond:
            self.running = False
            self.cond.notify()

    def _loop(self) -> None:
        while True:
            with self.cond:
                while self.running:
                    if self.pending:
                        row_id = min(self.pending, key=lambda r: self.pending[r][0])
                        wait = self.pending[row_id][0] - time.monotonic()
                        if wait <= 0:
                            break
                        self.cond.wait(wait)
                    else:
                        self.cond.wait()
                if not self.running:
                    return
                _, ticket, text, src, tgt = self.pending.pop(row_id)
            try:
                result = self.translate(text, src, tgt)
            except Exception as e:  # one bad line must not kill the worker
                result = f"(번역 실패: {e})"
            with self.cond:
                if self.ticket.get(row_id) != ticket:
                    continue
                self.done[row_id] = text
            self.on_result(row_id, text, result)
