#!/usr/bin/env bash
# 와인일기 맥미니 환경 점검 스크립트
#
# 사용법:
#   bash ops/bootstrap-mac.sh            점검만 함 (아무것도 바꾸지 않음)
#   bash ops/bootstrap-mac.sh --install  빠진 프로그램(uv, Node.js, ffmpeg, Python 3.12) 설치
#
# 비밀 값은 출력하지 않습니다. server/.env 와 ~/.netrc 는 '항목이 있는지'만 확인합니다.
# macOS 기본 bash(3.2)에서 동작하도록 작성했습니다.

set -euo pipefail

INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $arg  (--install 또는 --help)" >&2; exit 2 ;;
  esac
done

if [ "$(uname -s)" != "Darwin" ]; then
  echo "이 스크립트는 macOS(맥미니)에서 실행하세요." >&2
  exit 1
fi

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
N_OK=0
N_WARN=0
N_FAIL=0

ok()      { printf '  [OK]   %s\n' "$1"; N_OK=$((N_OK + 1)); }
warn()    { printf '  [주의] %s\n' "$1"; N_WARN=$((N_WARN + 1)); }
fail()    { printf '  [필요] %s\n' "$1"; N_FAIL=$((N_FAIL + 1)); }
hint()    { printf '         → %s\n' "$1"; }
section() { printf '\n== %s ==\n' "$1"; }
have()    { command -v "$1" >/dev/null 2>&1; }
file_mode() { stat -f '%Lp' "$1"; }

# ---------------------------------------------------------------------------
section "시스템"

arch="$(uname -m)"
if [ "$arch" = "arm64" ]; then
  ok "Apple Silicon ($arch)"
else
  fail "Apple Silicon이 아님 ($arch). mlx-whisper는 Apple Silicon 전용"
fi

ok "macOS $(sw_vers -productVersion)"

mem_gb=$(( $(sysctl -n hw.memsize) / 1073741824 ))
if [ "$mem_gb" -ge 16 ]; then
  ok "메모리 ${mem_gb}GB"
else
  warn "메모리 ${mem_gb}GB. Whisper large 모델에는 16GB 이상 권장"
fi

free_gb="$(df -g "$HOME" | awk 'NR==2 {print $4}')"
if [ "${free_gb:-0}" -ge 20 ]; then
  ok "남은 저장 공간 ${free_gb}GB"
else
  warn "남은 저장 공간 ${free_gb:-?}GB. 20GB 이상 권장"
fi

# ---------------------------------------------------------------------------
section "전원·원격 접속"

sleep_val="$(pmset -g | awk '$1=="sleep" {print $2; exit}')"
if [ "${sleep_val:-}" = "0" ]; then
  ok "시스템 잠자기 꺼짐"
else
  warn "시스템 잠자기가 켜져 있음 (${sleep_val:-알 수 없음}분)"
  hint "시스템 설정 → 에너지 → '디스플레이가 꺼져 있을 때 자동으로 잠자기 방지' 켜기"
fi

autorestart="$(pmset -g | awk '$1=="autorestart" {print $2; exit}')"
if [ "${autorestart:-}" = "1" ]; then
  ok "정전 후 자동 시동 켜짐"
else
  warn "정전 후 자동 시동 꺼짐"
  hint "시스템 설정 → 에너지 → '정전 후 자동으로 시동' 켜기"
fi

if nc -z -G 2 127.0.0.1 22 >/dev/null 2>&1; then
  ok "원격 로그인(SSH) 켜짐"
else
  warn "원격 로그인(SSH) 꺼짐"
  hint "시스템 설정 → 일반 → 공유 → 원격 로그인 켜기"
fi

# ---------------------------------------------------------------------------
section "필수 프로그램"

if xcode-select -p >/dev/null 2>&1; then
  ok "Xcode Command Line Tools"
else
  fail "Xcode Command Line Tools 없음"
  hint "xcode-select --install"
fi

if have git; then
  ok "git $(git --version | awk '{print $3}')"
else
  fail "git 없음 (Xcode Command Line Tools를 설치하면 함께 설치됨)"
fi

if ! have brew && [ -x /opt/homebrew/bin/brew ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
BREW=0
if have brew; then
  ok "Homebrew"
  BREW=1
else
  fail "Homebrew 없음"
  hint "https://brew.sh 의 설치 명령을 실행한 뒤 이 스크립트를 다시 실행"
fi

# need_pkg <명령> <brew 패키지> <설명>
need_pkg() {
  if have "$1"; then
    ok "$3: $("$1" --version 2>&1 | head -n 1 | cut -c 1-60)"
  elif [ "$INSTALL" = "1" ] && [ "$BREW" = "1" ]; then
    echo "  ... brew install $2"
    # </dev/null: 스크립트를 표준 입력으로 실행할 때(ssh ... 'bash -s' < 스크립트)
    # 설치 명령이 남은 스크립트 내용을 읽어 가지 않도록 막는다.
    brew install "$2" </dev/null
    if have "$1"; then ok "$3 설치 완료"; else fail "$3 설치 실패"; fi
  else
    fail "$3 없음"
    hint "bash ops/bootstrap-mac.sh --install  (또는 brew install $2)"
  fi
}

need_pkg uv uv "uv (Python 관리)"
need_pkg node node "Node.js"
need_pkg ffmpeg ffmpeg "ffmpeg (녹음 변환)"

if have node; then
  node_major="$(node -p 'process.versions.node.split(".")[0]')"
  if [ "$node_major" -lt 22 ]; then
    warn "Node.js $node_major 버전. 22 이상 권장"
    hint "brew upgrade node"
  fi
fi

if have uv; then
  if uv python find 3.12 >/dev/null 2>&1; then
    ok "Python 3.12 (uv)"
  elif [ "$INSTALL" = "1" ]; then
    echo "  ... uv python install 3.12"
    uv python install 3.12 </dev/null
    if uv python find 3.12 >/dev/null 2>&1; then ok "Python 3.12 설치 완료"; else fail "Python 3.12 설치 실패"; fi
  else
    fail "Python 3.12 없음"
    hint "bash ops/bootstrap-mac.sh --install  (또는 uv python install 3.12)"
  fi
fi

# ---------------------------------------------------------------------------
section "Tailscale"

TS=""
if have tailscale; then
  TS="tailscale"
elif [ -x /Applications/Tailscale.app/Contents/MacOS/Tailscale ]; then
  TS="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
fi

if [ -z "$TS" ]; then
  fail "Tailscale 없음"
  hint "https://tailscale.com/download 에서 macOS 앱을 설치하고 로그인"
elif ! have python3; then
  warn "python3가 없어 Tailscale 상태를 자세히 확인할 수 없음 (Xcode Command Line Tools 설치 후 다시 실행)"
else
  if [ "$TS" != "tailscale" ]; then
    warn "tailscale 명령이 PATH에 없음 (앱 안의 CLI를 사용함)"
    hint "Tailscale 앱 설정에서 CLI 설치를 켜거나 ~/.zshrc 에 추가: alias tailscale=$TS"
  fi
  ts_json="$("$TS" status --json 2>/dev/null || true)"
  ts_info="$(printf '%s' "$ts_json" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("ERROR"); sys.exit(0)
s = d.get("Self") or {}
print(d.get("BackendState", ""))
print((s.get("DNSName") or "").rstrip("."))
print("yes" if d.get("CertDomains") else "no")
print("yes" if s.get("KeyExpiry") else "no")
' 2>/dev/null || echo "ERROR")"

  if [ "$(printf '%s\n' "$ts_info" | sed -n 1p)" = "ERROR" ]; then
    fail "Tailscale 상태를 읽지 못함 (앱이 실행 중이고 로그인되어 있는지 확인)"
  else
    ts_state="$(printf '%s\n' "$ts_info" | sed -n 1p)"
    ts_dns="$(printf '%s\n' "$ts_info" | sed -n 2p)"
    ts_cert="$(printf '%s\n' "$ts_info" | sed -n 3p)"
    ts_expiry="$(printf '%s\n' "$ts_info" | sed -n 4p)"

    if [ "$ts_state" = "Running" ]; then
      ok "Tailscale 연결됨"
    else
      fail "Tailscale 연결 안 됨 (상태: ${ts_state:-알 수 없음})"
    fi

    if [ -n "$ts_dns" ]; then
      ok "맥미니 주소: https://$ts_dns"
    else
      fail "MagicDNS 이름 없음"
      hint "Tailscale 관리 화면 → DNS → MagicDNS 켜기"
    fi

    if [ "$ts_cert" = "yes" ]; then
      ok "HTTPS 인증서 사용 가능"
    else
      warn "HTTPS 인증서가 꺼져 있는 것으로 보임"
      hint "Tailscale 관리 화면 → DNS → HTTPS Certificates 켜기"
    fi

    if [ "$ts_expiry" = "yes" ]; then
      warn "이 기기의 Tailscale 키에 만료일이 있음 (만료되면 폰에서 접속이 끊김)"
      hint "Tailscale 관리 화면 → Machines → 맥미니 → Disable key expiry"
    fi
  fi
fi

# ---------------------------------------------------------------------------
section "GitHub 인증 (~/.netrc)"

netrc="$HOME/.netrc"
if [ -f "$netrc" ]; then
  if grep -Eq '(^|[[:space:]])machine[[:space:]]+github\.com([[:space:]]|$)' "$netrc"; then
    ok "~/.netrc에 github.com 항목 있음"
  else
    fail "~/.netrc에 github.com 항목 없음"
    hint "docs/SETUP_M0.md 4단계 참고"
  fi
  mode="$(file_mode "$netrc")"
  if [ "$mode" = "600" ] || [ "$mode" = "400" ]; then
    ok "~/.netrc 권한 $mode"
  else
    warn "~/.netrc 권한이 $mode (다른 사용자가 읽을 수 있음)"
    hint "chmod 600 ~/.netrc"
  fi
else
  fail "~/.netrc 없음"
  hint "docs/SETUP_M0.md 4단계 참고"
fi

if have git && git -C "$REPO_DIR" remote get-url origin >/dev/null 2>&1; then
  if GIT_TERMINAL_PROMPT=0 git -C "$REPO_DIR" ls-remote --heads origin >/dev/null 2>&1; then
    ok "GitHub 저장소 접속 성공 (git ls-remote)"
  else
    fail "GitHub 저장소 접속 실패 (토큰이나 저장소 주소 확인)"
  fi
fi

# ---------------------------------------------------------------------------
section "앱 설정 (server/.env)"

envf="$REPO_DIR/server/.env"
if [ -f "$envf" ]; then
  ok "server/.env 있음"
  # AI_PROVIDER에 맞는 API 키가 채워져 있는지 확인 (값은 출력하지 않음)
  provider="$(grep -E '^AI_PROVIDER=' "$envf" | tail -n 1 | cut -d= -f2- | tr -d " \"'\r" || true)"
  keyvar=""
  case "$provider" in
    openai) keyvar="OPENAI_API_KEY" ;;
    claude) keyvar="ANTHROPIC_API_KEY" ;;
    fake)   warn "AI_PROVIDER=fake (개발용. 실제 AI를 호출하지 않음)" ;;
    *)      fail "AI_PROVIDER 값이 올바르지 않음 (${provider:-비어 있음})"
            hint "server/.env 에서 openai, claude, fake 중 하나로 설정" ;;
  esac
  if [ -n "$keyvar" ]; then
    if grep -Eq "^${keyvar}=[^[:space:]]+" "$envf"; then
      ok "AI_PROVIDER=$provider, $keyvar 값 있음 (값은 표시하지 않음)"
    else
      fail "$keyvar 비어 있음 (AI_PROVIDER=$provider)"
      hint "nano server/.env 로 열어 직접 입력"
    fi
  fi
  mode="$(file_mode "$envf")"
  if [ "$mode" = "600" ] || [ "$mode" = "400" ]; then
    ok "server/.env 권한 $mode"
  else
    warn "server/.env 권한이 $mode"
    hint "chmod 600 server/.env"
  fi
else
  fail "server/.env 없음"
  hint "cp server/.env.example server/.env && chmod 600 server/.env"
fi

# ---------------------------------------------------------------------------
printf '\n결과: OK %d · 주의 %d · 필요 %d\n' "$N_OK" "$N_WARN" "$N_FAIL"
if [ "$N_FAIL" -gt 0 ]; then
  echo "'필요' 항목을 해결한 뒤 다시 실행하세요."
  exit 1
fi
echo "M0 점검을 통과했습니다."
