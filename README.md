# wine-diary (와인일기)

> GitHub: [onieoni/princess_wine](https://github.com/onieoni/princess_wine) (비공개)

마신 와인의 라벨을 찍고 별점을 매긴 뒤 맛을 말로 하면 AI가 정리해 주는 개인용 와인일기입니다.
아이폰과 안드로이드에서 웹앱(PWA)으로 쓰고, 데이터는 집의 맥미니에 저장합니다.

## 문서

| 문서 | 내용 |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | 요구사항 정의서 (결정 사항, 화면, 데이터 모델, AI 처리) |
| [docs/MVP_PLAN.md](docs/MVP_PLAN.md) | 1단계 개발 계획 (마일스톤 M0~M7, 구현 완료) |
| [docs/PHASE2_PLAN.md](docs/PHASE2_PLAN.md) | 2단계 개발 계획 (M8~M12: 재시음 매칭·매장에서 찾아보기, 검색, 달력·그래프, 셀러, 주문내역) |
| [docs/PHASE3_PLAN.md](docs/PHASE3_PLAN.md) | 3단계 개발 계획 (M13~M16: 통계·가성비 순위, 취향 분석·추천, CSV·사진 내보내기, 안드로이드·로그 정리) |
| [docs/SETUP_M0.md](docs/SETUP_M0.md) | M0 준비 가이드 (GitHub, 맥미니, Tailscale, API 키) |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | 운영 안내 (배포, 상태 보기, 재시작, 백업, 복원, 새 맥으로 옮기기) |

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

**3단계 M15 — 데이터 내보내기 (CSV + 사진 zip).** 앱 주소: https://selee-macmini.tail848bb5.ts.net (Tailscale 연결 필요)

- 아래쪽 탭: 🍷 기록 · 🔎 검색 · 🍾 셀러 · 📷 매장 · 📊 분석
- 분석 › 내 취향: AI가 지금까지의 기록(별점·맛·향·재구매·가격대, 메모 원문은 빼고)으로 취향 요약·좋아하는 것·덜 좋아하는 것·**다음에 사 볼 와인 3~5개**를 만들어 날짜별로 저장(지난 분석과 비교). 별점 있는 기록 5개부터
- 분석 › 기록 통계: 기간(전체·올해·최근 3개월)별 마신 병수·평균 별점·또 살래요 비율, 달마다 마신 병수 그래프, 많이 마신 종류·국가·품종(누르면 검색), 평균 맛, 가격대별 별점, **가성비 좋은 와인**(기준 별점 이상 중 병당 가격이 싼 순). 오프라인이면 마지막으로 받은 통계
- 홈: 작성 중 / 기록(목록·사진·달력 보기, 스크롤하면 더 불러옴), **+** 로 라벨 찍어 새 기록·셀러에서 고르기·매장에서 찾아보기·사진 없이 기록
- 셀러: 병 사진(라벨 인식)·직접 입력·**주문내역 붙여넣기**(개인정보를 지운 뒤 AI가 와인별로 나눔, 미리보기에서 고쳐서 넣기)로 넣기, 수량·병당 가격·산 곳·산 날·메모, **마시기**(그 와인에 연결된 새 기록 + 가격대 자동 + 수량 1 감소), 같은 와인 합치기
- 검색: 와인명·생산자·품종·산지·메모·총평·향·음식으로 찾기(띄어쓰기·표기 차이 무시), 종류·국가·품종·별점·재구매·가격대·기간 필터, 최신순·평점순. 오프라인이면 폰에 있는 기록에서
- 매장에서 찾아보기(📷): 병을 찍으면 마셔 본 와인인지와 내 평점(평균·지난번·기록별)을 보여 줌. 기록은 만들지 않음. 연결이 안 되면 이름으로 폰에 있는 내 와인에서 찾기
- 와인 상세: 와인 정보(수정), 평균 별점, 점수 변화 그래프(2번 이상), 평균 맛 막대·자주 나온 향, 시음 기록 목록, 이 와인 또 기록하기
- 기록 화면: 라벨 인식 → 와인 정보(수정·직접 입력, 마셔 본 와인에서 고르기) + "전에 마신 와인이에요 · 지난번 4.0점"·"혹시 이 와인인가요?" 후보, 별점(0.5 단위), 맛 메모 → AI 정리(수치·향·총평, 수정 가능), 가격대, 재구매 의향, 마신 날, 완료·삭제
- 오프라인: 연결이 없어도 기록은 폰에 저장되고, 앱을 열거나 연결되면 자동으로 올라감
- 내보내기(분석 › ⚙︎): 기록·와인·셀러 CSV(엑셀·넘버스용) + 원하면 사진까지 zip 하나로. 아이폰은 받은 뒤 '저장하기' → 파일에 저장
- 상태 화면(분석 화면의 ⚙︎): 동기화(올릴 것, 마지막 동기화), 백업, 환경 점검, 서버·AI 정보, 최근 30일 AI 사용량
- 백업: 맥미니가 매일 새벽 3시에 iCloud Drive › WineDiaryBackup 으로 DB 스냅샷(30일)과 사진을 백업

## 개발 (Windows PC)

```bash
# 서버: 테스트, 실행 (uv 필요)
cd server
uv sync
uv run pytest
uv run uvicorn app.main:app --port 8000

# 웹: 개발 서버 (/api 요청은 127.0.0.1:8000으로 넘김)
cd web
npm install
npm run dev
npm test        # 폰 저장소·업로드 대기열 테스트 (vitest)
npm run icons   # 앱 아이콘 다시 만들기 (public/icons, apple-touch-icon.png)
```

## 맥미니 운영

```bash
bash ops/bootstrap-mac.sh            # 환경 점검 (아무것도 바꾸지 않음)
bash ops/bootstrap-mac.sh --install  # 빠진 프로그램 설치 (uv, Node.js, ffmpeg, Python 3.12)
bash ops/deploy.sh                   # 최신 코드 받기 → 빌드 → 서비스·백업 예약 등록 → HTTPS 연결
bash ops/backup.sh                   # 지금 백업 (평소에는 launchd가 매일 03:00에 실행)
bash ops/restore-check.sh            # 최신 백업을 임시 폴더로 복원해 확인 (운영 데이터는 그대로)
```

이 PC에서 배포: `ssh selee@selee-macmini 'bash ~/wine-diary/ops/deploy.sh'`

- 서비스: launchd `local.winediary.server` (127.0.0.1:8000), `local.winediary.backup` (매일 03:00)
- 로그: `~/Library/Logs/wine-diary/server.log`, `backup.log`
- 데이터: `~/wine-diary-data/` (저장소 바깥), 백업: iCloud Drive › `WineDiaryBackup`
- 자세한 절차(복원 포함): [docs/RUNBOOK.md](docs/RUNBOOK.md)

## 비밀 정보 규칙

- AI API 키(OpenAI)는 맥미니의 `server/.env`에만 둡니다(git 제외).
- GitHub 인증 정보는 각 기기의 `~/.netrc`로 관리합니다.
- 키와 토큰은 코드, 커밋, 대화창에 넣지 않습니다.
