# Live Bilingual Captions — Windows · Linux

두 언어 음성을 듣고 **원문과 번역**을 항상 위에 뜨는 반투명 자막 창으로 보여 줍니다.
macOS 판(저장소 루트)의 Windows·Linux 판입니다.

- **무료 · 기기 안에서만.** API 키·가입·요금 없음. 인터넷은 첫 실행 때 모델을 받을 때만 씁니다.
- 음성 인식: [faster-whisper](https://github.com/SYSTRAN/faster-whisper)(Whisper, MIT)
- 번역: [M2M100](https://huggingface.co/facebook/m2m100_418M)(MIT) — 25개 언어 사이를 직접 번역
- 소리: **시스템 소리**(회의·영상, Windows WASAPI 루프백 / Linux PulseAudio·PipeWire 모니터) 또는 **마이크**
- 두 언어 중 들린 쪽을 자동으로 판별해 다른 쪽으로 번역합니다.

## 설치

**A. 실행 파일 (Python 불필요)** — [Releases](https://github.com/MOSW626/LiveBilingualCaptions/releases) 에서
`live-captions-windows-x64.zip` 또는 `live-captions-linux-x64.tar.gz` 를 받아 압축을 풀고
`live-captions` 를 실행합니다. 서명이 없어서 Windows 는 처음에 "알 수 없는 게시자" 경고를 띄웁니다
(추가 정보 → 실행).

**B. pip** — Python **3.10 ~ 3.13**:

```bash
pip install "git+https://github.com/MOSW626/LiveBilingualCaptions#subdirectory=desktop"
live-captions
```

첫 실행 때 모델 약 **600MB**(인식 base 145MB + 번역 467MB)를 내려받습니다. 그 뒤로는 오프라인으로 됩니다.

## 사용

- 창을 끌어서 옮기고, 오른쪽 아래 모서리로 크기를 바꿉니다.
- **우클릭 메뉴**(트레이 아이콘에도 같은 메뉴):
  - **언어 1 / 언어 2** — 25개: 한국어·영어·일본어·중국어·스페인어·프랑스어·독일어·이탈리아어·포르투갈어·
    힌디어·러시아어·우크라이나어·아랍어·히브리어·태국어·베트남어·인도네시아어·말레이어·튀르키예어·
    네덜란드어·폴란드어·스웨덴어·덴마크어·노르웨이어·핀란드어
  - **원문 언어** — 자동 판별 / 한 언어로 고정
  - **소리** — 시스템 소리 / 마이크
  - **인식 모델** — 자동(PC 속도를 재서 빠르면 small, 아니면 base) · base · small · medium
  - **번역 모델** — 기본(빠름) / 고품질(M2M100 1.2B, 느림, 1.2GB 추가 다운로드)
  - **용어집** — 인식이 자주 틀리는 이름·전문 용어를 한 줄에 하나씩
  - **글자 크기 · 배경 투명도**
  - **자막 기록 저장** — `문서/LiveBilingualCaptions/날짜 시각.txt` 에 원문과 번역을 시각과 함께 남깁니다
  - **클릭 통과** — 자막 창이 마우스를 가로채지 않게 합니다(트레이 아이콘이 있는 환경에서만, 끄는 것도 트레이에서)
- 설정 파일: Windows `%APPDATA%\LiveBilingualCaptions\settings.json`, Linux `~/.config/LiveBilingualCaptions/settings.json`

### 번역 다듬기 (선택, 유료)

기본 번역은 기기 안의 기계 번역이라 어색할 때가 있습니다. 메뉴의 **번역 다듬기**를 켜면 확정된 문장의
번역을 Claude(`claude-haiku-5-5`)가 직전 문장들을 문맥으로 보고 다듬습니다. 이 기능만은 자막 텍스트를
Anthropic API 로 보내고 **요금이 듭니다** — 켜지 않으면 아무것도 밖으로 나가지 않습니다.

키는 메뉴의 **Claude API 키…** 에 넣거나(설정 폴더에 저장), 환경에서 줍니다:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

## 속도와 GPU

- 그래픽카드 없이 CPU 로 돕니다. 실측(Apple M2, base): 말을 시작하고 첫 글자까지 약 1.7~2초,
  말이 끝나고 확정까지 약 1.1~1.3초, 번역 0.6~1.2초.
- NVIDIA GPU 와 **CUDA 12 + cuDNN 9** 가 이미 설치돼 있으면 자동으로 GPU 를 씁니다(없으면 조용히 CPU).
  이 패키지가 CUDA 를 직접 설치하지는 않습니다(수 GB).

## OS별 주의

- **Linux Wayland(GNOME 등)** 에서는 앱이 스스로 "항상 위"를 강제할 수 없습니다. 이렇게 실행하세요:
  `QT_QPA_PLATFORM=xcb live-captions`
- Linux 는 PulseAudio 또는 PipeWire(pipewire-pulse) 가 필요합니다. 대부분의 데스크톱 배포판엔 기본으로 있습니다.
- GNOME 은 확장 없이는 트레이 아이콘을 안 보여 줍니다 — 그 경우 메뉴는 창 우클릭으로만 열리고 "클릭 통과"는 숨겨집니다.
- macOS 에서도 마이크로는 동작하지만(개발용), 맥에서는 루트의 네이티브 앱을 쓰세요.

## 확인된 환경

| OS | 시스템 소리 | 마이크 | 어떻게 확인했나 |
|---|---|---|---|
| Windows (Server 2025 러너) | ✓ | ? | CI: 가상 스피커로 음성을 재생 → 루프백 캡처 → 자막·번역 |
| Ubuntu 26.04 | ✓ | ? | CI: PulseAudio 가상 스피커로 같은 검사 |
| macOS 26 (M2) | — | ✓ | 개발 환경에서 직접 |

CI 는 가상 장치라서 **실제 스피커·헤드폰·블루투스** 조합은 아직 사람이 확인하지 못했습니다.
문제가 있으면 이슈로 OS·Python 버전과 로그를 알려 주세요
(실행 파일판 Windows 로그: `%APPDATA%\LiveBilingualCaptions\live-captions.log`).

## 개발

```bash
cd desktop
python3.13 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest tests -q
.venv/bin/python -m lbc.app --selftest tests/data/jfk.wav   # 장치·창 없이 인식+번역
.venv/bin/python scripts/probe.py --pair ko,en a.wav        # 실시간 속도로 흘려 지연 측정 (16kHz mono wav)
.venv/bin/python scripts/e2e_system_audio.py                # 스피커로 재생 → 시스템 소리 캡처 → 자막
```

실행 파일: `pip install -e '.[build]' && sh scripts/build_exe.sh` → `dist/live-captions/`.
태그 `desktop-v*` 를 push 하면 GitHub Actions 가 Windows·Linux 실행 파일을 만들어 Releases 에 올립니다.

## 라이선스

MIT. 모델: Whisper(MIT), M2M100(MIT). 시험용 음성 `tests/data/jfk.wav` 는 퍼블릭 도메인(1961년 취임 연설).
