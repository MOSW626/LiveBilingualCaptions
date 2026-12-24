"""Optional: polish final machine translations with Claude, using the last few lines as context.

Off by default. Costs money and sends caption text to Anthropic, so it only runs when the user
turns it on and supplies a key (menu, or ANTHROPIC_API_KEY / `ant auth login`).
"""
import os
import queue
import stat
import threading
from pathlib import Path
from typing import Callable

RowId = tuple[int, int]
MODEL = "claude-haiku-5-5"  # captions wait on this call: the fast tier, thinking off

# Same instruction as the macOS app (Sources/CaptionsCore/RefinementPrompt.swift).
INSTRUCTION = """\
실시간 자막의 기계 번역을 다듬어라. "직전 대화"는 같은 화자가 방금까지 말한 문장들과 \
그때 채택된 번역이다 — 같은 대화의 연속이니 고유명사·기술 용어·존댓말 톤을 그 번역들과 \
일관되게 유지하라.

출력은 반드시 "이번 기계 번역"과 같은 언어로 쓴다 — 원문 언어로 되돌리지 마라.
문맥에 맞춰 자연스럽게 고친 번역문만 출력하라. 설명·따옴표·접두어를 붙이지 마라.
내용을 추가하거나 빼지 마라. 고칠 것이 없으면 기계 번역을 그대로 출력하라."""


def content(draft: str, source: str, context: list[str]) -> str:
    block = "\n\n".join(context) if context else "(없음)"
    return f"직전 대화:\n{block}\n\n이번 원문: {source}\n이번 기계 번역: {draft}"


class RefineError(Exception):
    pass


class ClaudeRefiner:
    def __init__(self, api_key: str | None = None, model: str = MODEL, client=None):
        import anthropic

        # No key given: the SDK resolves ANTHROPIC_API_KEY or an `ant auth login` profile.
        self.client = client or (anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic())
        self.model = model

    def refine(self, draft: str, source: str, context: list[str]) -> str:
        import anthropic

        try:
            response = self.client.with_options(timeout=6.0, max_retries=0).messages.create(
                model=self.model,
                max_tokens=600,
                system=INSTRUCTION,
                thinking={"type": "disabled"},
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": content(draft, source, context)}],
            )
        except TypeError as e:  # the SDK's "could not resolve authentication method"
            raise RefineError("API 키가 없습니다 — 메뉴의 'Claude API 키…'에서 넣어 주세요") from e
        except anthropic.AuthenticationError as e:
            raise RefineError("API 키가 올바르지 않습니다") from e
        except anthropic.RateLimitError as e:
            raise RefineError("요청 한도 초과") from e
        except anthropic.APIStatusError as e:
            raise RefineError(f"API 오류 {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise RefineError("네트워크 오류") from e
        if response.stop_reason == "refusal":  # HTTP 200: check before reading content
            raise RefineError("거부됨")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise RefineError("빈 응답")
        return text


class RefineWorker:
    """One background thread; keeps the last `window` (source, adopted translation) pairs per
    source language as context so terms and tone stay consistent."""

    def __init__(self, refine: Callable[[str, str, list[str]], str],
                 on_result: Callable[[RowId, str, str], None],
                 on_error: Callable[[str], None] = lambda msg: None, window: int = 8):
        self.refine, self.on_result, self.on_error, self.window = refine, on_result, on_error, window
        self.jobs: queue.Queue = queue.Queue()
        self.history: list[list[str]] = []  # [language, source, translation]
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, row_id: RowId, source: str, draft: str, lang: str) -> None:
        self.jobs.put((row_id, source, draft, lang))

    def stop(self) -> None:
        self.jobs.put(None)

    def _loop(self) -> None:
        while (job := self.jobs.get()) is not None:
            row_id, source, draft, lang = job
            context = [f"원문: {s}\n번역: {t}" for l, s, t in self.history if l == lang][-self.window:]
            pair = [lang, source, draft]
            self.history = (self.history + [pair])[-self.window * 2:]
            try:
                improved = self.refine(draft, source, context).strip()
            except Exception as e:  # a failed polish just leaves the machine translation
                self.on_error(str(e))
                continue
            if improved and improved not in (draft, source):
                pair[2] = improved  # later lines see the adopted wording
                self.on_result(row_id, source, improved)


def key_path(settings_path: Path) -> Path:
    return Path(settings_path).with_name("anthropic_key")


def load_key(settings_path: Path) -> str | None:
    try:
        return key_path(settings_path).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def save_key(settings_path: Path, key: str) -> None:
    path = key_path(settings_path)
    if not key.strip():
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key.strip(), encoding="utf-8")
    if os.name != "nt":
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)  # owner only
