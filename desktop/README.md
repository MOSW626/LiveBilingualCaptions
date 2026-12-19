# Live Bilingual Captions — Windows · Linux

두 언어 음성을 듣고 **원문과 번역**을 항상 위에 뜨는 반투명 자막 창으로 보여 줍니다.
macOS 판(저장소 루트)의 Windows·Linux 판입니다.

- **무료 · 기기 안에서만.** API 키·가입·요금 없음. 인터넷은 첫 실행 때 모델을 받을 때만 씁니다.
- 음성 인식: [faster-whisper](https://github.com/SYSTRAN/faster-whisper)(Whisper, MIT)
- 번역: [M2M100 418M](https://huggingface.co/facebook/m2m100_418M)(MIT) — 25개 언어 사이를 직접 번역
- 소리: **시스템 소리**(회의·영상, Windows WASAPI 루프백 / Linux PulseAudio·PipeWire 모니터) 또는 **마이크**
- 두 언어 중 들린 쪽을 자동으로 판별해 다른 쪽으로 번역합니다.

## 설치

Python **3.10 ~ 3.13** 이 필요합니다.

```bash
pip install "git+https://github.com/MOSW626/LiveBilingualCaptions#subdirectory=desktop"
live-captions
```

첫 실행 때 모델 약 **600MB**(인식 base 145MB + 번역 467MB)를 내려받습니다. 그 뒤로는 오프라인으로 됩니다.

## 사용

- 창을 끌어서 옮기고, 오른쪽 아래 모서리로 크기를 바꿉니다.
- **우클릭 메뉴**에서 바꿉니다:
  - 언어 1 / 언어 2 (25개: 한국어·영어·일본어·중국어·스페인어·프랑스어·독일어·이탈리아어·포르투갈어·힌디어·
    러시아어·우크라이나어·아랍어·히브리어·태국어·베트남어·인도네시아어·말레이어·튀르키예어·네덜란드어·
    폴란드어·스웨덴어·덴마크어·노르웨이어·핀란드어)
  - 원문 언어: 자동 판별 / 한 언어로 고정
  - 소리: 시스템 소리 / 마이크
  - 인식 모델: base(빠름) · small(정확) · medium(느림) — 큰 모델은 처음 고를 때 더 받습니다
  - 용어집: 인식이 자주 틀리는 이름·전문 용어를 한 줄에 하나씩
- 설정 파일: Windows `%APPDATA%\LiveBilingualCaptions\settings.json`, Linux `~/.config/LiveBilingualCaptions/settings.json`

## 속도와 GPU

- 그래픽카드 없이 CPU 로 돕니다. 말 끝에서 번역이 뜨기까지 보통 수 초 걸립니다.
- NVIDIA GPU 와 **CUDA 12 + cuDNN 9** 가 이미 설치돼 있으면 자동으로 GPU 를 씁니다(없으면 조용히 CPU).
  이 패키지가 CUDA 를 직접 설치하지는 않습니다(수 GB).

## OS별 주의

- **Linux Wayland(GNOME 등)** 에서는 앱이 스스로 "항상 위"를 강제할 수 없습니다. 이렇게 실행하세요:
  `QT_QPA_PLATFORM=xcb live-captions`
- Linux 는 PulseAudio 또는 PipeWire(pipewire-pulse) 가 필요합니다. 대부분의 데스크톱 배포판엔 기본으로 있습니다.
- macOS 에서도 마이크로는 동작하지만(개발용), 맥에서는 루트의 네이티브 앱을 쓰세요.

## 확인된 환경

| OS | 시스템 소리 | 마이크 | 비고 |
|---|---|---|---|
| macOS 26 (M2) | — | ✓ | 개발 환경 |
| Windows 11 | ? | ? | 확인해 주시면 표를 채웁니다 |
| Ubuntu / Fedora | ? | ? | 확인해 주시면 표를 채웁니다 |

문제가 있으면 이슈로 OS·Python 버전·터미널에 찍힌 메시지를 알려 주세요.

## 개발

```bash
cd desktop
python3.13 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest tests -q
# 실음성 지연 측정 (16kHz mono wav)
.venv/bin/python scripts/probe.py --pair ko,en a.wav
```

## 라이선스

MIT. 모델: Whisper(MIT), M2M100(MIT).
