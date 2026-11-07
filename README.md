# wine-diary (와인일기)

> GitHub: [onieoni/princess_wine](https://github.com/onieoni/princess_wine) (비공개)

마신 와인의 라벨을 찍고 별점을 매긴 뒤 맛을 말로 하면 AI가 정리해 주는 개인용 와인일기입니다.
아이폰과 안드로이드에서 웹앱(PWA)으로 쓰고, 데이터는 집의 맥미니에 저장합니다.

## 문서

| 문서 | 내용 |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | 요구사항 정의서 (결정 사항, 화면, 데이터 모델, AI 처리) |
| [docs/MVP_PLAN.md](docs/MVP_PLAN.md) | 1단계 개발 계획 (마일스톤 M0~M7) |
| [docs/SETUP_M0.md](docs/SETUP_M0.md) | M0 준비 가이드 (GitHub, 맥미니, Tailscale, API 키) |

## 구성

```
폰 (PWA) ──HTTPS(Tailscale)──▶ 맥미니: FastAPI + SQLite + Whisper ──▶ OpenAI API
```

```
wine-diary/
├─ docs/     문서
├─ server/   FastAPI 백엔드 (M1부터)
├─ web/      React PWA (M1부터)
└─ ops/      맥미니 점검·배포·백업 스크립트
```

## 현재 상태

**M0 — 준비 단계.** 진행 방법은 [docs/SETUP_M0.md](docs/SETUP_M0.md)를 참고하세요.

맥미니 환경 점검:

```bash
bash ops/bootstrap-mac.sh            # 점검만 (아무것도 바꾸지 않음)
bash ops/bootstrap-mac.sh --install  # 빠진 프로그램 설치 (uv, Node.js, ffmpeg, Python 3.12)
```

## 비밀 정보 규칙

- AI API 키(OpenAI)는 맥미니의 `server/.env`에만 둡니다(git 제외).
- GitHub 인증 정보는 각 기기의 `~/.netrc`로 관리합니다.
- 키와 토큰은 코드, 커밋, 대화창에 넣지 않습니다.
