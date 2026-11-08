# 와인일기 운영 안내 (RUNBOOK)

맥미니에서 돌아가는 와인일기 서버를 배포하고, 살펴보고, 백업에서 되살리는 방법입니다.
명령은 따로 적지 않으면 **맥미니 터미널**에서 실행합니다. PC에서는 앞에 `ssh selee@selee-macmini '...'`를 붙이면 됩니다.

## 한눈에 보기

| 항목 | 위치 |
|---|---|
| 앱 주소 | https://selee-macmini.tail848bb5.ts.net (Tailscale 연결 필요) |
| 코드 | `~/wine-diary` (GitHub `onieoni/princess_wine`) |
| 데이터 | `~/wine-diary-data/` (`wine.db`, `media/`, `backup-status.json`) |
| 비밀 설정 | `~/wine-diary/server/.env` (OpenAI 키. git과 백업에 넣지 않음) |
| 서버 서비스 | launchd `local.winediary.server` (127.0.0.1:8000) |
| 백업 예약 | launchd `local.winediary.backup` (매일 03:00) |
| 로그 | `~/Library/Logs/wine-diary/server.log`, `backup.log` |
| 백업 위치 | iCloud Drive › `WineDiaryBackup` (`db/` 스냅샷 30일, `files/` 사진·파일) |

## 배포

```bash
bash ~/wine-diary/ops/deploy.sh            # 최신 코드 받기 → 빌드 → 서비스·백업 예약 다시 등록 → 상태 확인
bash ~/wine-diary/ops/deploy.sh --no-pull  # 받지 않고 지금 코드로만
```

- PC에서: `ssh selee@selee-macmini 'bash ~/wine-diary/ops/deploy.sh'`
- DB 구조가 바뀌는 배포(새 마이그레이션) 전에는 먼저 백업합니다: `launchctl kickstart gui/$(id -u)/local.winediary.backup`
- 배포 스크립트 자체가 바뀌면 받은 뒤 새 스크립트로 다시 실행합니다.

## 상태 보기

```bash
curl -s http://127.0.0.1:8000/api/health          # 버전, AI, 작업 대기열, 마지막 백업
launchctl print gui/$(id -u)/local.winediary.server | grep -E "state|last exit"
tail -n 50 ~/Library/Logs/wine-diary/server.log
tail -n 20 ~/Library/Logs/wine-diary/backup.log
```

앱의 **⚙︎ 상태** 화면에서도 동기화, 백업, 서버 정보를 볼 수 있습니다.

## 재시작

```bash
launchctl kickstart -k gui/$(id -u)/local.winediary.server   # 서버 다시 시작
```

맥미니를 다시 켜면 서버와 백업 예약은 로그인할 때 자동으로 살아납니다 (launchd 사용자 에이전트).

## 백업

- 매일 새벽 3시에 `ops/backup.sh`가 돕니다. 그 시각에 맥미니가 잠들어 있었으면 깨어난 뒤 실행됩니다.
- 하는 일
  1. `sqlite3 .backup`으로 DB를 복사합니다(서버가 켜져 있어도 안전). 무결성 검사를 통과하면 `db/wine-날짜-시각.db`로 올립니다.
  2. 사진·녹음 등 데이터 폴더를 `files/`로 복사합니다. 앱에서 지운 사진도 백업에는 남습니다.
  3. 30일이 넘은 DB 스냅샷은 지웁니다.
  4. 결과를 `~/wine-diary-data/backup-status.json`에 남깁니다. 앱 상태 화면에 나옵니다.
- 지금 바로 백업: `launchctl kickstart gui/$(id -u)/local.winediary.backup` (또는 `bash ~/wine-diary/ops/backup.sh`)
- 백업이 실패하면 상태 화면에 빨간 글씨로 나옵니다. 이틀 넘게 백업이 안 돼도 경고가 뜹니다. 원인은 `backup.log`에서 봅니다.
- 아이폰 **파일** 앱 › iCloud Drive › WineDiaryBackup 에서도 백업 파일을 볼 수 있습니다.

## 복원 점검 (가끔 한 번)

```bash
bash ~/wine-diary/ops/restore-check.sh
```

최신 백업을 임시 폴더로 복원합니다. 그 데이터로 임시 서버(127.0.0.1:8020, 가짜 AI)를 띄워 기록 수와 사진이 그대로인지 확인한 뒤 임시 폴더를 지웁니다. 운영 데이터와 서비스는 건드리지 않습니다. 특정 스냅샷을 점검하려면 파일 경로를 인자로 줍니다.

## 실제 복원 (데이터를 백업 시점으로 되돌릴 때)

> 지금 데이터는 지우지 않고 옆으로 옮겨 둡니다. 확인이 끝난 뒤에 지울지 정합니다.

```bash
B="$HOME/Library/Mobile Documents/com~apple~CloudDocs/WineDiaryBackup"
ls "$B/db"                                    # 되돌릴 스냅샷 고르기 (wine-YYYYMMDD-HHMMSS.db)
brctl download "$B"                           # iCloud에만 있고 맥에 없는 파일이 있으면 내려받기

launchctl bootout gui/$(id -u)/local.winediary.server          # 1) 서버 멈추기
mv ~/wine-diary-data ~/wine-diary-data.before-restore-$(date +%Y%m%d-%H%M%S)   # 2) 지금 데이터 옮겨 두기
mkdir -p ~/wine-diary-data
rsync -a "$B/files/" ~/wine-diary-data/                         # 3) 사진·파일
cp "$B/db/wine-YYYYMMDD-HHMMSS.db" ~/wine-diary-data/wine.db    #    DB (고른 스냅샷)
bash ~/wine-diary/ops/deploy.sh --no-pull                       # 4) 서비스 다시 등록·시작, 상태 확인
```

- 서버가 시작할 때 DB 마이그레이션을 자동으로 적용하므로, 예전 스냅샷도 그대로 열립니다.
- **스냅샷 이후에 만든 기록은 사라집니다.** 폰 앱도 다음에 목록을 받을 때 서버에 없는 기록을 폰에서 정리합니다. 단, 폰에서 아직 못 올린 변경은 연결되면 다시 올라갑니다.
- 옮겨 둔 `~/wine-diary-data.before-restore-*` 폴더에는 복원 직전 데이터가 그대로 있습니다. 필요하면 그 폴더로 되돌릴 수 있습니다.

## 새 맥으로 옮길 때

1. `docs/SETUP_M0.md`대로 Homebrew, Tailscale, GitHub(`~/.netrc`)를 준비하고 저장소를 `~/wine-diary`에 받습니다.
2. `bash ~/wine-diary/ops/bootstrap-mac.sh --install`로 uv, Node.js, ffmpeg, Python을 설치합니다.
3. `server/.env`를 `server/.env.example`에서 만들고 OpenAI 키를 다시 넣습니다. 키는 백업에 없습니다.
4. 같은 Apple ID로 iCloud Drive를 켜고, 위 **실제 복원** 3~4단계로 데이터를 넣습니다(1~2단계는 건너뜀).
5. 폰에서 새 맥의 Tailscale 주소로 앱을 다시 설치합니다. 주소가 바뀌면 폰 저장소가 새로 시작됩니다.

## 자주 생기는 문제

| 증상 | 확인할 것 |
|---|---|
| 폰에서 앱이 안 열림 | 폰의 Tailscale이 켜져 있는지, AdGuard 같은 DNS 앱이 `*.ts.net`을 막는지 (SETUP_M0.md) |
| 홈에 '📴 올릴 것 N' | 맥미니가 켜져 있는지, 맥미니 Tailscale이 켜져 있는지. 연결되면 앱을 다시 열면 올라감 |
| AI 정리가 안 됨 | 상태 화면의 AI 오류, `server.log`, OpenAI 키·잔액 |
| 백업 실패 | `backup.log`, 맥미니에서 iCloud Drive가 켜져 있는지, 저장 공간 |
| Tailscale 연결이 끊김 | 관리 화면에서 맥미니의 key expiry를 껐는지 (기본 180일) |
