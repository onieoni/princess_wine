#!/bin/bash
# 복원 점검 (맥미니에서 실행)
#   최신 백업(DB 스냅샷 + 파일)을 임시 폴더로 복원하고, 그 데이터로 임시 서버를 띄워
#   기록 수와 사진이 그대로인지 확인한다.
#   운영 데이터(~/wine-diary-data)와 실행 중인 서비스는 건드리지 않는다.
#   임시 서버: 127.0.0.1:8020, 가짜 AI, 작업 처리 끔. 끝나면 임시 폴더를 지운다.
#
# 사용법:  bash ~/wine-diary/ops/restore-check.sh [스냅샷 파일]

set -Eeuo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$HOME/Library/Mobile Documents/com~apple~CloudDocs/WineDiaryBackup}"
PORT="${RESTORE_CHECK_PORT:-8020}"
PY="$REPO_DIR/server/.venv/bin/python"
BASE="http://127.0.0.1:$PORT"

snapshot="${1:-$(find "$BACKUP_DIR/db" -name 'wine-*.db' -type f | sort | tail -n 1)}"
[ -n "$snapshot" ] && [ -f "$snapshot" ] || { echo "스냅샷이 없습니다: $BACKUP_DIR/db" >&2; exit 1; }

TMP="$(mktemp -d "${TMPDIR:-/tmp}/wine-restore-check.XXXXXX")"
PID=""
cleanup() {
  if [ -n "$PID" ]; then kill "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true; fi
  rm -rf "$TMP"
}
trap cleanup EXIT

echo "==> 복원: $(basename "$snapshot") + 파일 → $TMP"
cp "$snapshot" "$TMP/wine.db"
rsync -a "$BACKUP_DIR/files/" "$TMP/"

echo "==> 임시 서버 실행 (포트 $PORT)"
(cd "$REPO_DIR/server" && DATA_DIR="$TMP" AI_PROVIDER=fake TRANSCRIBER=fake WORKER_ENABLED=false \
  exec .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port "$PORT") >"$TMP/server.log" 2>&1 &
PID=$!
for _ in $(seq 1 40); do
  curl -fsS "$BASE/api/health" >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fsS "$BASE/api/health" >/dev/null || { echo "임시 서버가 뜨지 않았습니다:" >&2; tail -n 30 "$TMP/server.log" >&2; exit 1; }

echo "==> 확인"
expected="$(sqlite3 "file:$snapshot?immutable=1" "SELECT count(*) FROM tasting;")"
photos_expected="$(sqlite3 "file:$snapshot?immutable=1" "SELECT count(*) FROM photo;")"
# 목록 API로 모든 기록을 받고, 각 기록의 사진 원본·썸네일을 실제로 받아 본다
"$PY" - "$BASE" "$expected" "$photos_expected" <<'PY'
import json, sys, urllib.request

base, expected, photos_expected = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])

def get(path):
    with urllib.request.urlopen(base + path) as res:
        return res.status, res.read()

ids, cursor = [], None
while True:
    q = f"/api/tastings?limit=100" + (f"&cursor={cursor}" if cursor else "")
    page = json.loads(get(q)[1])
    ids += [t["id"] for t in page["items"]]
    cursor = page["next_cursor"]
    if not cursor:
        break

urls = []
for tid in ids:
    detail = json.loads(get(f"/api/tastings/{tid}")[1])
    for p in detail["photos"]:
        urls += [p["url"], p["thumb_url"]]
bad = [u for u in urls if get(u)[0] != 200]

print(f"기록: {len(ids)}개 (스냅샷 {expected}개)")
print(f"사진: {len(urls) // 2}장 (스냅샷 {photos_expected}장), 원본·썸네일 {len(urls) - len(bad)}/{len(urls)}개 열림")
ok = len(ids) == expected and len(urls) // 2 == photos_expected and not bad
print("복원 점검 통과" if ok else "복원 점검 실패")
sys.exit(0 if ok else 1)
PY
