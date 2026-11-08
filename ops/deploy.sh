#!/usr/bin/env bash
# 와인일기 배포 (맥미니에서 실행)
#   최신 코드 받기 → 서버 의존성 → 웹앱 빌드 → 서비스 재시작 → 상태 확인 → HTTPS 연결
#
# 사용법:
#   맥미니에서:  bash ~/wine-diary/ops/deploy.sh
#   이 PC에서:   ssh selee@selee-macmini 'bash ~/wine-diary/ops/deploy.sh'
#   --no-pull   git pull 없이 지금 코드로만 배포

set -euo pipefail

PULL=1
for arg in "$@"; do
  case "$arg" in
    --no-pull) PULL=0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $arg" >&2; exit 2 ;;
  esac
done

[ "$(uname -s)" = "Darwin" ] || { echo "맥미니(macOS)에서 실행하세요." >&2; exit 1; }

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="local.winediary.server"
BACKUP_LABEL="local.winediary.backup"
PORT=8000
LOG_DIR="$HOME/Library/Logs/wine-diary"
TS="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
command -v tailscale >/dev/null 2>&1 && TS="tailscale"

if ! command -v brew >/dev/null 2>&1 && [ -x /opt/homebrew/bin/brew ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi

step() { printf '\n==> %s\n' "$1"; }

cd "$REPO_DIR"

if [ "$PULL" = "1" ]; then
  step "최신 코드 받기"
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "맥미니 저장소에 커밋되지 않은 변경이 있어 중단합니다:" >&2
    git status --short --untracked-files=no >&2
    exit 1
  fi
  before="$(git rev-parse HEAD)"
  GIT_TERMINAL_PROMPT=0 git pull --ff-only </dev/null
  # 지금 실행 중인 것은 받기 전의 스크립트다. 배포 스크립트가 바뀌었으면 새 것으로 다시 실행한다
  if ! git diff --quiet "$before" HEAD -- ops/deploy.sh; then
    echo "배포 스크립트가 바뀌어 새 스크립트로 다시 실행합니다."
    exec bash "$REPO_DIR/ops/deploy.sh" --no-pull
  fi
fi
git log --oneline -1

step "서버 의존성 (uv sync)"
(cd server && uv sync --frozen --no-dev </dev/null)

step "웹앱 빌드"
(cd web && npm ci --no-audit --no-fund </dev/null && npm run -s build </dev/null)

domain="gui/$(id -u)"

# launchd 템플릿(ops/launchd/라벨.plist)을 채워 설치하고 다시 불러온다
install_agent() {
  local label="$1" dst="$HOME/Library/LaunchAgents/$1.plist"
  mkdir -p "$LOG_DIR" "$HOME/Library/LaunchAgents"
  sed -e "s|__REPO_DIR__|$REPO_DIR|g" -e "s|__LOG_DIR__|$LOG_DIR|g" -e "s|__PORT__|$PORT|g" \
    "$REPO_DIR/ops/launchd/$label.plist" > "$dst.tmp"
  mv "$dst.tmp" "$dst"
  if launchctl print "$domain/$label" >/dev/null 2>&1; then
    launchctl bootout "$domain/$label" 2>/dev/null || true
    # 이전 것이 완전히 내려갈 때까지 잠시 기다린다
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      launchctl print "$domain/$label" >/dev/null 2>&1 || break
      sleep 0.5
    done
  fi
  launchctl bootstrap "$domain" "$dst"
}

step "서비스 등록·재시작 (launchd)"
install_agent "$LABEL"

step "백업 예약 (launchd, 매일 03:00 → iCloud Drive/WineDiaryBackup)"
install_agent "$BACKUP_LABEL"
echo "지금 백업하려면: launchctl kickstart $domain/$BACKUP_LABEL"

step "상태 확인"
ok=0
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 0.5
done
if [ "$ok" != "1" ]; then
  echo "서버가 응답하지 않습니다. 최근 로그:" >&2
  tail -n 40 "$LOG_DIR/server.log" >&2 || true
  exit 1
fi
curl -fsS "http://127.0.0.1:$PORT/api/health"
echo

step "HTTPS 연결 (tailscale serve)"
# 'tailscale status'는 꺼져 있어도 0을 돌려주므로 실제 상태(Running)를 확인한다
if "$TS" status --json 2>/dev/null | grep -Eq '"BackendState": *"Running"'; then
  "$TS" serve --bg "$PORT" >/dev/null
  "$TS" serve status
else
  # serve 설정은 Tailscale에 저장되어 있어, Tailscale을 다시 켜면 그대로 살아난다
  echo "주의: 맥미니의 Tailscale이 꺼져 있어 이 단계를 건너뜁니다. 폰에서 접속하려면 Tailscale을 켜 주세요."
fi

echo
echo "배포 완료. 로그: $LOG_DIR/server.log"
