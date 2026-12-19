# 윈도우·리눅스판 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `desktop/`에 Python 실시간 양국어 자막 오버레이(윈도우·리눅스용, 맥에서도 실행 가능)를 만든다.

**Architecture:** 캡처 스레드 → 큐 → 스트리밍 인식(faster-whisper, LocalAgreement-2) → 자막 줄 상태 → 번역 워커(M2M100) → Qt 시그널 → PySide6 오버레이. 로직(`languages`, `settings`, `captions`, `streaming`, `translate`의 워커)은 모델 없이 테스트한다.

**Tech Stack:** Python 3.10–3.13, faster-whisper, ctranslate2, sentencepiece, huggingface_hub, soundcard, numpy, PySide6-Essentials, pytest.

**Spec:** `docs/superpowers/specs/2026-12-19-desktop-windows-linux-design.md` (특히 "구현 전 실측으로 바꾼 것")

## Global Constraints

- 무료·기기 안. API 키 없음. PyTorch·`argostranslate`·`nvidia-*` 의존 금지.
- 번역 모델 `jncraton/m2m100_418M-ct2-int8`, 인식 기본 `base`(선택 `small`/`medium`), CPU `int8`, CUDA는 `ctranslate2.get_cuda_device_count() > 0`이고 로드 성공할 때만.
- 언어 25개: ko en ja zh es fr de it pt hi ru uk ar he th vi id ms tr nl pl sv da no fi. 기본 쌍 ko/en.
- 임시 줄 번역 디바운스 300ms, 확정 줄은 즉시. 무음 0.8초 = 발화 종료. 버퍼 상한 15초. 재인식 주기 1초.
- 개발 venv: `desktop/.venv` (python3.13). 테스트: `desktop/.venv/bin/pytest desktop/tests -q`.
- 사용자 문구는 한국어. 커밋 메시지 끝 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. 발화가 15초 넘게 무음 없이 이어짐 → 버퍼를 잘라도 이미 확정된 줄이 사라지거나 중복되면 안 된다. (Task 3 테스트)
2. Whisper가 무음·잡음에 "Thank you." 같은 환각을 냄 → RMS가 무음 기준 미만인 구간은 인식에 보내지 않는다. (Task 3 테스트)
3. 늦게 도착한 옛 번역이 새 번역을 덮음 → 번호표로 버린다. (Task 4 테스트)
4. 설정 파일이 깨졌거나 옛 키/모르는 언어 코드 → 기본값으로 뜬다, 크래시 없음. (Task 1 테스트)
5. 쌍에 없는 제3 언어로 판별됨 → 쌍 중 확률 높은 쪽으로 고정. (Task 3 테스트, 가짜 판별 함수)

---

### Task 1: 뼈대 + 언어 표 + 설정

**Files:**
- Create: `desktop/pyproject.toml`, `desktop/lbc/__init__.py`, `desktop/lbc/languages.py`, `desktop/lbc/settings.py`, `desktop/tests/test_languages_settings.py`, `desktop/.gitignore` (`.venv/`, `__pycache__/`)

**Interfaces — Produces:**
- `Language(code: str, name: str, full_width: bool)` frozen dataclass. `code`는 Whisper·M2M 공통 코드.
- `LANGUAGES: list[Language]` (25개, 위 순서), `BY_CODE: dict[str, Language]`, `DEFAULT_PAIR = ("ko", "en")`
- `pair(codes) -> tuple[Language, Language]` — 둘 다 유효하고 서로 다르면 그대로, 아니면 기본 쌍.
- `Settings` dataclass: `pair: list[str]=["ko","en"]`, `mode: str="auto"`(또는 쌍 중 한 코드), `source: str="system"`(`"mic"`), `model: str="base"`, `terms: list[str]=[]`, `geometry: list[int] | None=None`
- `load(path: Path) -> Settings` (없음/깨짐/타입 틀림 → 기본값, 모르는 키 무시, `mode`가 쌍에 없으면 `"auto"`), `save(s: Settings, path: Path)`, `default_path() -> Path` (`QStandardPaths` 대신 `platformdirs` 없이: 윈도우 `%APPDATA%/LiveBilingualCaptions`, 그 외 `~/.config/LiveBilingualCaptions`, 파일명 `settings.json`)

- [ ] **Step 1:** venv: `/opt/homebrew/bin/python3.13 -m venv desktop/.venv && desktop/.venv/bin/pip install -e 'desktop[dev]'` (`pyproject`: deps 위 목록, extra `dev=[pytest]`, script `live-captions = "lbc.app:main"`)
- [ ] **Step 2: 실패 테스트**

```python
def test_25_languages_and_default_pair():
    assert len(LANGUAGES) == 25 and BY_CODE["ko"].full_width and not BY_CODE["en"].full_width
    assert [l.code for l in pair(["ja", "ko"])] == ["ja", "ko"]
    assert [l.code for l in pair(["ko", "ko"])] == ["ko", "en"]
    assert [l.code for l in pair(["xx", "en"])] == ["ko", "en"]

def test_settings_roundtrip_and_garbage(tmp_path):
    p = tmp_path / "s.json"
    assert load(p) == Settings()
    s = Settings(pair=["ja", "en"], mode="ja", terms=["Kubernetes"]); save(s, p); assert load(p) == s
    p.write_text("{not json"); assert load(p) == Settings()
    p.write_text('{"pair": ["ja","en"], "mode": "ko", "zzz": 1, "terms": "x"}')
    got = load(p); assert got.pair == ["ja", "en"] and got.mode == "auto" and got.terms == []
```

- [ ] **Step 3:** 실행 → FAIL(import 오류). 구현. 실행 → PASS.
- [ ] **Step 4:** 커밋 `feat(desktop): 뼈대·언어 표·설정`

### Task 2: 자막 줄 (`captions.py`)

**Files:** Create `desktop/lbc/captions.py`, `desktop/tests/test_captions.py`

**Interfaces — Produces:**
- `Segment(text: str, complete: bool)`; `segment(text: str, final: bool, cap: int) -> list[Segment]` — macOS `CaptionSegmenter` 규칙: `. ? ! 。 ？ ！` 뒤에서 끊음, 부호 없이 `cap`자 넘으면 마지막 공백에서(없으면 `cap`에서) 끊음, 앞뒤 공백 제거, 마지막 조각은 `final`일 때만 complete. 상태 없음: 같은 앞부분에 대해 늘어난 텍스트를 넣으면 앞 조각들이 그대로 재현돼야 함.
- `cap_for(lang: Language) -> int` — full_width 40, 그 외 80.
- `Row(id: tuple[int, int], original: str, final: bool, translation: str = "")`
- `CaptionState(max_rows: int = 3)`: `apply(utt_id: int, text: str, final: bool, lang: Language) -> list[Row]` (바뀐 줄만 반환), `set_translation(row_id, text) -> bool` (줄이 아직 있으면 True), `rows -> list[Row]` (오래된 → 최신, 최근 `max_rows`개), `clear()`.

- [ ] **Step 1: 실패 테스트**

```python
def test_split_and_stability():
    a = segment("Hello there. How are", False, 80)
    assert [(s.text, s.complete) for s in a] == [("Hello there.", True), ("How are", False)]
    b = segment("Hello there. How are you?", True, 80)
    assert b[0] == a[0] and b[1] == Segment("How are you?", True)

def test_cap_cuts_without_spaces():
    segs = segment("가" * 90, False, 40)
    assert [len(s.text) for s in segs] == [40, 40, 10] and segs[0].complete

def test_rows_keep_order_and_trim():
    st = CaptionState(max_rows=3); ko = BY_CODE["ko"]
    st.apply(1, "첫 문장입니다. 둘째", False, ko)
    st.apply(1, "첫 문장입니다. 둘째 문장입니다.", True, ko)
    st.apply(2, "셋째. 넷째.", True, ko)
    assert [r.original for r in st.rows] == ["둘째 문장입니다.", "셋째.", "넷째."]
    assert [r.id for r in st.rows] == [(1, 1), (2, 0), (2, 1)]
    assert st.set_translation((1, 0), "x") is False   # 밀려난 줄
```

- [ ] **Step 2:** FAIL 확인 → 구현 → PASS. 커밋 `feat(desktop): 자막 줄 나누기·상태`

### Task 3: 스트리밍 인식 (`streaming.py`, `transcribe.py`)

**Files:** Create `desktop/lbc/streaming.py`, `desktop/lbc/transcribe.py`, `desktop/tests/test_streaming.py`

**Interfaces:**
- `Word(text: str, start: float, end: float)` (초, 버퍼 시작 기준)
- `Event(utt_id: int, text: str, final: bool, language: str)` — `text`는 그 발화의 누적 전체(확정+임시).
- `Streamer(transcribe, detect, pair: tuple[str, str], fixed: str | None = None, sr=16000, step=1.0, max_buffer=15.0, silence_end=0.8, silence_rms=0.008)`
  - `transcribe(audio: np.ndarray, language: str, prompt: str) -> list[Word]`
  - `detect(audio: np.ndarray) -> dict[str, float]` (언어 → 확률)
  - `push(chunk: np.ndarray) -> list[Event]`, `flush() -> list[Event]`
- `WhisperBackend(model_size: str, terms: list[str])` in `transcribe.py`: `.transcribe(...)`, `.detect(...)` — 위 시그니처를 만족. `word_timestamps=True`, `beam_size=1`, `vad_filter=False`(무음은 Streamer가 거름), `initial_prompt`=terms를 ", "로, `hotwords` 같은 문자열. CUDA 시도 후 실패 시 CPU int8.

알고리즘(시그니처가 정하지 않는 부분):
```
push: 버퍼에 붙임. 마지막 silence_end초 RMS < silence_rms 이고 발화가 열려 있으면 → 발화 종료(final Event, 버퍼·상태 초기화, utt_id += 1).
      버퍼 전체 RMS < silence_rms 이면 인식 안 함(환각 방지).
      새 오디오가 step초 쌓였을 때만 인식:
        언어 미정이면 detect(버퍼) → pair 두 언어 중 확률 높은 쪽으로 고정(fixed면 그것).
        words = transcribe(버퍼, lang, prompt=이 발화의 확정 텍스트)
        LocalAgreement-2: 직전 hypothesis와 이번 것의 공통 앞부분(정규화: 소문자, 앞뒤 구두점 제거 비교) 중 미확정분을 확정.
        첫 확정이 생기는 순간 한 번만 detect 재실행 → 언어가 바뀌면 확정 취소하고 새 언어로 다시 인식.
        Event(final=False, text=확정+임시).
      버퍼 > max_buffer초: 마지막 확정 단어의 end까지 버퍼 앞을 잘라내고, 잘라낸 단어들은 "고정 접두"로 보관(텍스트에 계속 포함).
final 텍스트 = 고정 접두 + 확정 + 마지막 임시.
```

- [ ] **Step 1: 실패 테스트** — 가짜 transcribe는 스크립트된 단어 리스트를 차례로 반환, 가짜 detect는 dict 반환. 오디오는 `np.full(n, 0.1)`(말) / `np.zeros(n)`(무음).

```python
def test_local_agreement_commits_common_prefix_then_final_on_silence():
    hyps = [["Hello", "word"], ["Hello", "world", "how"], ["Hello", "world", "how", "are", "you"]]
    s = make_streamer(hyps, detect={"en": .9, "ko": .1})
    ev = feed(s, speech(3.0)) + feed(s, silence(1.0))
    assert ev[-1].final and ev[-1].text == "Hello world how are you" and ev[-1].language == "en"
    assert all(e.utt_id == 0 for e in ev)

def test_silence_only_never_calls_transcribe():
    s = make_streamer([], detect={"en": 1.0}); feed(s, silence(5.0)); assert s_calls(s) == 0

def test_third_language_maps_to_pair():
    s = make_streamer([["안녕"]] * 3, detect={"ja": .7, "ko": .2, "en": .1})
    assert feed(s, speech(2.0))[-1].language == "ko"

def test_buffer_trim_keeps_committed_text():
    # 20초 연속 발화, 매 인식이 같은 접두를 늘려 감 → 15초 넘어서 잘라도 최종 텍스트에 첫 단어 포함, 중복 없음
    ...
    assert final.text.split()[0] == "w0" and len(set(final.text.split())) == len(final.text.split())
```

- [ ] **Step 2:** FAIL → 구현 → PASS.
- [ ] **Step 3: 실음성 확인(모델 필요, pytest 아님):** `desktop/scripts/probe.py <wav...>` — wav(16k mono)를 0.1초 조각으로 실시간 속도로 `Streamer`(+ Task 4 번역)에 흘리고, 발화마다 "오디오 시작 → 첫 임시", "말 끝 → 번역 표시" ms와 최종 원문·번역을 출력. 이 Task에서는 번역 없이 원문만, Task 4 후 번역 추가.
  Run: `say -v Yuna -o /tmp/ko.aiff "안녕하세요, 오늘 회의를 시작하겠습니다."; afconvert -f WAVE -d LEI16@16000 -c 1 /tmp/ko.aiff /tmp/ko.wav; desktop/.venv/bin/python desktop/scripts/probe.py /tmp/ko.wav`
  Expected: 최종 원문이 문장과 거의 같고 language=ko.
- [ ] **Step 4:** 커밋 `feat(desktop): 스트리밍 인식`

### Task 4: 번역 (`translate.py`)

**Files:** Create `desktop/lbc/translate.py`, `desktop/tests/test_translate.py`; Modify `desktop/scripts/probe.py`

**Interfaces:**
- `M2MTranslator()`: `translate(text: str, src: str, tgt: str) -> str` — `snapshot_download("jncraton/m2m100_418M-ct2-int8")`, 토큰 `[f"__{src}__"] + sp.encode(text, out_type=str) + ["</s>"]`, `target_prefix=[[f"__{tgt}__"]]`, `beam_size=2`, `max_decoding_length=256`, 결과 첫 토큰(언어 태그) 제거 후 decode. 내부 lock으로 직렬화.
- `TranslationWorker(translate: Callable[[str, str, str], str], on_result: Callable[[tuple[int,int], str], None], debounce=0.3)`: `submit(row_id, text, src, tgt, final: bool)`, `stop()`. 데몬 스레드 하나. 같은 `row_id`에 새 submit이 오면 번호표 증가 → 진행 중/대기 중인 옛 결과는 `on_result`로 내보내지 않음. `final`은 디바운스 없이 즉시, 임시는 마지막 submit 후 0.3초 조용할 때. `text`가 직전 번역한 것과 같으면 다시 안 함.

- [ ] **Step 1: 실패 테스트** (가짜 translate: `lambda t, s, g: t.upper()`, 느린 버전은 `time.sleep`)

```python
def test_final_immediate_partial_debounced():
    out = []; w = TranslationWorker(fake, lambda i, t: out.append((i, t)), debounce=0.3)
    w.submit((0, 0), "a", "en", "ko", False); w.submit((0, 0), "ab", "en", "ko", False)
    time.sleep(0.1); assert out == []
    w.submit((0, 1), "c", "en", "ko", True); wait_until(lambda: ((0, 1), "C") in out)
    wait_until(lambda: ((0, 0), "AB") in out); assert ((0, 0), "A") not in out

def test_stale_result_dropped():
    # translate가 "old"에 0.5초 걸리고 그 사이 "new"(final) submit → on_result에 "OLD" 없음, "NEW" 있음
```

- [ ] **Step 2:** FAIL → 구현 → PASS.
- [ ] **Step 3:** probe.py에 번역 추가(쌍의 다른 언어로). Run 위 ko.wav + `say -v Samantha` en.wav. Expected: 번역이 자연스럽고 지연 ms 출력. 수치를 커밋 메시지에 적는다.
- [ ] **Step 4:** 커밋 `feat(desktop): M2M100 번역 워커`

### Task 5: 소리·오버레이·앱 배선

**Files:** Create `desktop/lbc/audio.py`, `desktop/lbc/overlay.py`, `desktop/lbc/app.py`

**Interfaces:**
- `audio.start(source: str, on_chunk: Callable[[np.ndarray], None]) -> Callable[[], None]` (중지 함수). `soundcard`: system → `sc.get_microphone(sc.default_speaker().name, include_loopback=True)`, mic → `sc.default_microphone()`. `recorder(samplerate=16000, channels=1)`로 0.1초씩 `record`, 다채널이면 평균. 데몬 스레드. 맥에서 system은 지원 안 됨 → 예외 메시지를 상태줄에 표시.
- `Overlay(QWidget)`: `show_rows(rows: list[Row])`, `set_status(text: str)`, 시그널 `settings_changed(Settings)`, `quit_requested()`. 플래그 `FramelessWindowHint | WindowStaysOnTopHint | Tool`, `WA_TranslucentBackground`, 배경 rgba(0,0,0,170) 둥근 모서리, 드래그 이동, `QSizeGrip` 크기 조절. 줄마다 원문(13px 회색, 최대 2줄) + 번역(20px 흰색, `wordWrap`). 번역이 없으면 원문만. 우클릭 `QMenu`: 언어 1 ▸ / 언어 2 ▸ (25개, 같은 걸 고르면 둘을 맞바꿈), 모드 ▸ 자동/언어1/언어2, 소리 ▸ 시스템/마이크, 모델 ▸ base/small/medium, 용어집…(`QInputDialog.getMultiLineText`, 줄당 하나), 종료. 창 이동·크기 변경 시 geometry를 settings에 저장.
- `app.main()`: 설정 로드 → `Overlay` → 백그라운드 스레드에서 모델 로드(상태 "모델 받는 중… (첫 실행만)") → `Streamer`·`TranslationWorker` → `audio.start`. 인식 스레드가 큐에서 조각을 꺼내 `Streamer.push`, Event는 Qt 시그널(`QObject` 브리지, `Signal(object)`)로 UI 스레드에 넘김 → `CaptionState.apply` → 바뀐 줄마다 `worker.submit`(src=Event.language, tgt=쌍의 다른 쪽) → `on_result`도 시그널로 UI 스레드 → `set_translation` → `show_rows`. 설정이 바뀌면 파이프라인 전체를 멈추고 새로 시작(단순하게, 모델은 크기 바뀔 때만 재로드). Ctrl+C로도 종료(`signal.signal(SIGINT, SIG_DFL)`).

- [ ] **Step 1:** 구현.
- [ ] **Step 2: 확인(맥):** `desktop/.venv/bin/live-captions` 실행 → 우클릭에서 소리=마이크 → `say -v Samantha "This is a live caption test."`를 스피커로 재생 → 오버레이에 원문·번역이 뜨는지 스크린샷(`screencapture -x /tmp/lbc.png`)으로 확인. 설정 파일에 바뀐 값이 남는지 확인.
- [ ] **Step 3:** 전체 `pytest` PASS 확인 후 커밋 `feat(desktop): 오버레이·캡처·앱 배선`

### Task 6: 문서·CI·공개

**Files:** Create `desktop/README.md`, `.github/workflows/desktop.yml`; Modify `README.md`(루트에 윈도우·리눅스판 링크 한 단락), `CLAUDE.md`(desktop 명령·제약 몇 줄)

- [ ] **Step 1:** `desktop/README.md`: 설치(`pip install "git+https://github.com/MOSW626/LiveBilingualCaptions#subdirectory=desktop"`, Python 3.10–3.13), 실행 `live-captions`, 첫 실행 약 600MB 다운로드, 우클릭 메뉴, GPU(CUDA 12/cuDNN 9 있으면 자동), 리눅스 Wayland는 `QT_QPA_PLATFORM=xcb live-captions`, 리눅스 PortAudio 불필요·PulseAudio/PipeWire 필요, "확인된 환경" 표(macOS 마이크 ✓, Windows ?, Linux ?), 라이선스(앱 MIT, M2M100 MIT, Whisper MIT).
- [ ] **Step 2:** CI: `windows-latest`, `ubuntu-latest` × python 3.12, `pip install ./desktop[dev]`, `pytest desktop/tests -q`, `python -c "import lbc.app"`(ubuntu는 `QT_QPA_PLATFORM=offscreen`, `libegl1` 설치).
- [ ] **Step 3:** 커밋 `docs(desktop): README·CI`, `git push`. CI 결과를 `gh run watch`로 확인하고 실패하면 고친다.
