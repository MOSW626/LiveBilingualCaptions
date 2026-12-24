# Live Bilingual Captions — 윈도우·리눅스판 설계

날짜: 2026-12-19 · 위치: 이 저장소 `desktop/`

## 왜

macOS판은 애플 프레임워크(SpeechAnalyzer·Translation·ScreenCaptureKit)에 묶여 있어 다른 OS에서
못 쓴다. 이 앱을 **GitHub에 오픈소스로 공개해 윈도우·리눅스 사람도 쓰게** 하는 게 목적이다.
사용자 본인용 특정 PC가 아니라, 저장소를 보고 오는 불특정 다수가 대상이다.

## 목표

- 윈도우 10/11, 리눅스(PipeWire/PulseAudio 데스크톱)에서 실시간 양국어 자막 오버레이.
- **무료·기기 안에서만** 동작. API 키·요금·계정 없음. 첫 실행 때 모델만 내려받는다.
- 그래픽카드 없는 보통 노트북 CPU에서도 쓸 만한 속도. GPU(CUDA)가 있으면 자동으로 쓴다.
- 소리 입력: 시스템 소리(회의·영상) 또는 마이크.
- 언어 쌍 선택 + 자동 판별(둘 중 들린 언어를 원문으로, 다른 쪽으로 번역).
- 사용자 용어집(고유명사 인식 보정).

## 비목표

- 실행 파일(.exe/AppImage) 배포·서명. macOS판과 같이 소스만 공개하고 `pip`로 설치한다.
- 클라우드 인식/번역, LLM 다듬기(macOS판의 Claude/OpenAI refiner)는 v1에서 뺀다.
- macOS 지원. 코드가 맥에서도 돌긴 하지만(개발·확인용), 맥 사용자는 네이티브판을 쓴다.
- 자막 기록 저장, 단축키 커스터마이즈 같은 부가 기능.

## 반목표 (이러면 실패)

- 설치에 수 GB(예: PyTorch)를 끌어오는 것. 받아서 바로 써 보기 어려워진다.
- 키·가입을 요구하는 것.
- 자막이 3초 넘게 늦거나, 이미 나온 줄 순서가 뒤엉키는 것(macOS판에서 고친 버그를 되풀이).

## 제약

- 개발 맥에서 윈도우·리눅스 실기기 확인 불가. **OS별 소리 캡처와 오버레이 창 동작만** 미확인으로 남고,
  인식·번역·자막 로직·화면은 맥에서 같은 코드로 확인한다.
- Python 3.10–3.13 (`argostranslate` 등 일부 패키지가 3.14 휠 미제공, 2026-12 확인).
- 리눅스 Wayland(GNOME)는 앱이 스스로 "항상 위" 를 강제할 수 없다. X11/XWayland(`QT_QPA_PLATFORM=xcb`)
  에서는 된다. README에 적는다.

## 접근 (검토한 셋)

1. **Python + 오픈 모델, 기기 안 — 선택.** faster-whisper + 오픈 번역 모델 + `soundcard` + PySide6.
   같은 코드가 맥에서 돌아 대부분을 직접 검증할 수 있다. Whisper가 스트리밍 엔진이 아니라
   1~2초 단위로 끊어 처리해야 하는 게 대가.
2. Rust/Tauri + whisper.cpp — 실행 파일 하나로 가볍지만 개발량 2~3배, 실기기 없이 고치기 어렵다.
3. 클라우드 API(Deepgram + DeepL 등) — 빠르고 정확하지만 키·요금이 필요해 "받아서 바로 무료" 목적과 어긋난다.

사용자가 1번을 골랐다(2026-12-19).

## 구성

```
desktop/
  pyproject.toml        # 패키지 lbc-desktop, 명령 `live-captions`
  README.md             # 설치·사용·OS별 주의
  lbc/
    audio.py            # 소리 캡처 → 16kHz mono float32 조각
    transcribe.py       # faster-whisper 스트리밍 래퍼
    translate.py        # 번역
    captions.py         # 자막 줄 상태 + 문장 끊기 (macOS CaptionState/CaptionSegmenter 이식)
    languages.py        # 지원 언어 표
    settings.py         # JSON 설정 저장/불러오기
    overlay.py          # PySide6 오버레이 창 + 우클릭 메뉴
    app.py              # 배선, 진입점
  tests/                # pytest, 로직만
```

### 소리 (`audio.py`)

- `soundcard` 라이브러리 하나로 처리: 시스템 소리는 `sc.get_microphone(sc.default_speaker().name,
  include_loopback=True)`(윈도우 WASAPI 루프백, 리눅스 Pulse/PipeWire 모니터), 마이크는 `sc.default_microphone()`.
- 16kHz mono로 받아 백그라운드 스레드에서 큐에 넣는다.

### 인식 (`transcribe.py`)

- faster-whisper, 기본 모델 `small`(CPU int8). GPU 감지 시 `cuda`/`float16`. 설정에서 `base`/`small`/`medium` 선택.
- 스트리밍 방식: 오디오를 버퍼에 쌓고 약 1초마다 "확정 안 된 구간"을 다시 인식한다.
  - 직전 결과와 이번 결과의 공통 앞부분(LocalAgreement-2 방식)은 **확정(final)**, 나머지는 **임시(partial)**.
  - 확정된 만큼 버퍼 앞을 잘라낸다. 버퍼가 15초를 넘으면 마지막 문장 경계에서 강제로 자른다.
  - Whisper 내장 VAD(`vad_filter=True`)로 무음 구간을 건너뛴다. 무음이 0.8초 이어지면 발화 종료 → 남은 것을 확정.
- 자동 판별: 발화 첫 인식 때 Whisper 언어 판별 확률을 **쌍의 두 언어로만 좁혀** 고르고, 그 발화가 끝날 때까지 고정한다.
  (macOS판의 "두 엔진 동시 실행 + 중재"가 필요 없다 — Whisper는 한 모델이 다국어다.)
- 용어집: `initial_prompt`에 용어를 넣고, faster-whisper `hotwords`에도 넣는다.

### 번역 (`translate.py`)

- (아래 "구현 전 실측으로 바꾼 것"에 따라 M2M100으로 대체됨. 다음 두 줄은 원안.)
- Argos Translate 패키지 색인의 모델(CTranslate2 + SentencePiece, OPUS 기반)을 쓴다.
- **`argostranslate` 패키지 자체는 설치하지 않는다** — `stanza`(PyTorch)를 끌어와 수 GB가 된다(반목표).
  대신 색인 JSON에서 모델 zip을 받아 `ctranslate2.Translator` + `sentencepiece`로 직접 돌린다(수십 줄).
  문장 분리는 우리 `captions.py`가 이미 한다.
- 직접 모델이 없는 쌍(예: ko→ja)은 영어를 거친다(ko→en→ja).
- 확정 줄은 바로 번역, 임시 줄은 마지막 변경 후 300ms 디바운스 후 번역(CPU 아끼기). 줄마다 번호표를 둬서
  늦게 도착한 옛 번역이 새 번역을 덮지 않게 한다(macOS Translator와 같은 규칙).

### 언어 (`languages.py`)

- 고를 수 있는 언어 = Whisper 지원 ∩ Argos 번역 가능(직접 또는 영어 경유). 1차 목록은 macOS판 26개 중
  이 조건을 만족하는 것. 표는 코드에 고정, 실제 모델 존재는 첫 사용 때 확인.

### 자막 (`captions.py`)

- macOS `CaptionState`/`CaptionSegmenter`의 규칙을 이식한다:
  - 발화 하나의 누적 텍스트를 문장부호로 줄로 나누고, 문장부호 없이 길어지면 글자 수 상한에서 끊는다.
  - 줄 ID는 (발화 번호, 문장 번호)로 안정적이라 갱신 때 순서가 안 바뀐다.
  - 화면에는 최근 N줄(기본 3)만.

### 오버레이 (`overlay.py`)

- PySide6(`PySide6-Essentials`만 의존 — 전체 PySide6는 WebEngine까지 끌어온다).
- 테두리 없음, 반투명 검은 배경, 항상 위, 작업표시줄에 안 뜸, 드래그로 이동, 모서리로 크기 조절.
- 줄마다 원문(작게, 회색, 2줄 제한) + 번역(크게, 흰색, 줄 수 제한 없음).
- 우클릭 메뉴: 언어 1/언어 2, 자동/고정, 소리 입력(시스템/마이크), 모델 크기, 용어집 편집, 종료.
- 첫 실행 모델 다운로드 중엔 오버레이에 진행 상태를 글로 띄운다.

### 설정 (`settings.py`)

- OS별 사용자 설정 폴더의 `settings.json`(`QStandardPaths.AppConfigLocation`). 없는 키는 기본값.
- 기본: 언어 쌍 ko/en, 자동, 시스템 소리, `small`, 창 위치.

### 스레드

- 캡처 스레드 → 큐 → 인식 스레드 → (Qt 시그널) → UI 스레드. 번역은 별도 워커 스레드 하나.
- UI 객체는 UI 스레드에서만 만진다 — Qt 시그널로만 넘긴다.

## 검증

- `pytest`: `captions.py`(문장 끊기·줄 순서 안정성), 스트리밍 확정 로직(가짜 인식 결과 시퀀스로), 번역 번호표.
- 맥에서 실음성 확인: `say`로 만든 ko/en/ja 오디오 파일을 파이프라인에 흘려 원문·번역이 나오는지 보는 스크립트 하나
  (`desktop/scripts/probe.py`, macOS판 실음성 프로브와 같은 역할).
- 맥에서 마이크로 앱을 띄워 오버레이를 눈으로 확인.
- 윈도우·리눅스 실기기: 사용자 몫. README에 "확인된 환경" 표를 두고 비워 둔다.

## 설계자가 정한 것 (리뷰 질문에 대한 답, 2026-12-19)

- **지연 기준**: "말 끝 → 그 줄의 번역이 화면에" 3초 이내, 기준 기기는 개발 맥의 CPU(GPU 미사용)로 측정.
  `small`이 못 맞추면 기본 모델을 `base`로 내리고 버퍼 상한을 줄인다. 임시(partial) 원문은 더 빨라야 한다(목표 1.5초).
  프로브 스크립트가 이 두 숫자를 찍는다.
- **GPU**: pip로 CUDA 라이브러리(`nvidia-*`)를 끌어오지 않는다. 시스템에 CUDA 12/cuDNN 9가 이미 있으면 쓰고,
  없거나 로드 실패면 조용히 CPU로. 설치 용량 한도에 모델 다운로드는 안 넣되, 기본 설정의 첫 다운로드 합계는 1GB 미만.
- **자동 판별 범위**: macOS판과 같은 수준 — 발화 단위로 고른다. 무음 없이 언어를 바꿔 이어 말하는 경우는 v1 범위 밖.
  첫 1초 판별이 불안하므로, 발화의 첫 확정 시점에 한 번 더 판별해 바뀌었으면 그 발화를 새 언어로 다시 인식한다(한 번만).
  쌍에 없는 제3 언어는 두 언어 중 확률이 높은 쪽으로 처리(macOS와 같음).
- **자동 용어 학습(ContextHintExtractor)**: v1에서 이식하지 않는다. Whisper `initial_prompt`가 최근 텍스트로 차면
  환각·표류를 일으키는 알려진 문제가 있어서다. 용어집은 인식에만 쓰고 번역엔 쓰지 않는다(macOS와 같음).
- **설치·CI**: PyPI에 올리지 않는다. `pip install "git+https://github.com/MOSW626/LiveBilingualCaptions#subdirectory=desktop"`.
  GitHub Actions로 `windows-latest`·`ubuntu-latest`에서 설치·import·`pytest`를 돌린다(실기기 대신 최소 확인).

## 구현 전 실측으로 바꾼 것 (2026-12-19)

- **번역 모델: Argos → M2M100 418M**(`jncraton/m2m100_418M-ct2-int8`, MIT, 467MB). Argos ko→en이 쉬운 문장
  "내일 오후 세 시에 다시 만나요."를 "Follow us"로 내는 환각을 보였다. M2M100은 같은 문장을 "We will meet again
  tomorrow at 3 p.m."으로 냈고, 100개 언어 사이를 **직접** 번역해 영어 경유가 필요 없다(코드가 줄어든다).
  NLLB-200은 품질은 비슷하나 CC-BY-NC(비상업)라 MIT 저장소의 기본값으로 부적합.
- **기본 인식 모델: `small` → `base`**. 첫 다운로드 합계를 1GB 아래로(base 145MB + M2M 467MB). `small`은 설정에서.
  (측정 당시 이 맥 부하 평균이 40을 넘어 속도 수치는 신뢰할 수 없었다 — 구현 뒤 프로브로 다시 잰다.)
- **언어 25개**: macOS판 26개 중 zh-TW 제외(Whisper·M2M 모두 중국어 하나만 안다). 노르웨이어 코드는 `no`.

## 남긴 결정 (빌더 재량)

- 스트리밍 확정 알고리즘의 세부 수치(재인식 주기, 버퍼 상한, 무음 판정 시간)는 측정으로 조정.
- 패키징 세부(`pyproject.toml` 구성, 진입점 이름)와 아이콘 재사용.
- 다운로드 모델 저장 위치(Hugging Face 캐시 기본값 + Argos 모델은 설정 폴더 아래).

## 업그레이드 (2026-12-24~25)

사용자가 다섯 가지를 전부 요청했다. 정한 것과 실측:

- **CI 실기기 대용 검증**: 우분투는 PulseAudio null sink, 윈도우는 가상 스피커(`LABSN/sound-ci-helpers`)를 만들고
  `scripts/e2e_system_audio.py` 가 음성을 스피커로 재생 → 시스템 소리 캡처 → 자막에 "country" 가 나오는지 본다.
  두 OS 모두 통과. 이 검사가 윈도우 첫 실행 실패(COM 초기화 순서)를 잡았다.
- **실행 파일**: PyInstaller onedir, 태그 `desktop-v*` 로 Releases 게시. 원래 비목표였으나 "일반 사용자도 쓰게"로 바뀌었다.
  진입점 맨 앞 `multiprocessing.freeze_support()` 필수 — 없으면 자기 복제(fork bomb).
- **속도**(M2, 부하 낮을 때, base): 첫 임시 1.7~2.0초, 말 끝→확정 1.1~1.3초, 번역 0.6~1.2초 — 3초 목표 충족.
  인식 1회 비용: base 0.40초, small 1.4초(3.5배). CPU 스레드는 4 이상에서 거의 안 빨라진다(0.30→0.27초).
  그래서 "자동"은 base 인코더 1회가 0.15초 미만일 때만 small 을 고른다.
- **번역 품질**: 고품질 모델(M2M100 1.2B) 선택지 + 선택형 Claude 다듬기(`claude-haiku-5-5`, 공식 SDK, 생각 끔, 6초 제한,
  직전 8문장 문맥 — macOS판과 같은 지시문). 지연이 중요한 경로라 Haiku 계열을 쓴다(macOS판도 Haiku).
  OpenAI 다듬기는 옮기지 않았다(요청 시 추가). 이 맥에는 API 키가 없어 **실제 API 호출은 확인하지 못했다** —
  요청 형태는 가짜 클라이언트 테스트와 SDK 인자 검증(연결 실패까지 도달)으로만 확인.
- **편의**: 글자 크기, 배경 투명도, 자막 기록(`문서/LiveBilingualCaptions/`), 클릭 통과(트레이가 있을 때만, 저장 안 함),
  트레이 메뉴. 화면 설정은 파이프라인을 다시 시작하지 않는다.
