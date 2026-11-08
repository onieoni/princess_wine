#!/bin/bash
# 와인일기 백업 (맥미니에서 실행). launchd(local.winediary.backup)가 매일 새벽 3시에 실행한다.
#   1) DB 스냅샷: sqlite3 .backup → 무결성 검사 → iCloud Drive/WineDiaryBackup/db/wine-날짜.db
#      (30일 넘은 스냅샷은 지운다)
#   2) 사진·녹음 등 파일: rsync → iCloud Drive/WineDiaryBackup/files/
#      (앱에서 지운 사진도 백업에는 남긴다)
#   3) 결과를 DATA_DIR/backup-status.json 에 남긴다 (앱 상태 화면에 표시)
#
# 사용법:  bash ~/wine-diary/ops/backup.sh
# 바꿀 수 있는 값(환경 변수): DATA_DIR, BACKUP_DIR, BACKUP_KEEP_DAYS
#
# API 키가 든 server/.env 는 백업하지 않는다 (복원할 때 다시 넣는다. docs/RUNBOOK.md 참고)

set -Eeuo pipefail

DATA_DIR="${DATA_DIR:-$HOME/wine-diary-data}"
ICLOUD_DIR="$HOME/Library/Mobile Documents/com~apple~CloudDocs"
BACKUP_DIR="${BACKUP_DIR:-$ICLOUD_DIR/WineDiaryBackup}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-30}"
STATUS="$DATA_DIR/backup-status.json"
STAMP="$(date +%Y%m%d-%H%M%S)"
WORK="$DATA_DIR/backups/.work-$STAMP"
STEP="준비"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

# JSON 문자열로 감싼다 (따옴표·역슬래시·줄바꿈 처리)
json_str() { printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr '\n\t' '  ')"; }

# 지난번 성공 시각 (실패해도 앱에 마지막 성공 시각을 보여 주려고 남긴다)
previous_ok_at() {
  [ -f "$STATUS" ] || return 0
  sed -n 's/.*"last_ok_at": *"\([^"]*\)".*/\1/p' "$STATUS" | head -n 1
}

write_status() { # ok(true|false) 메시지 [스냅샷 이름] [스냅샷 수]
  local now last_ok
  now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if [ "$1" = "true" ]; then last_ok="$now"; else last_ok="$(previous_ok_at)"; fi
  {
    printf '{"ok": %s, "at": %s, "last_ok_at": %s, "message": %s, ' \
      "$1" "$(json_str "$now")" "$(if [ -n "$last_ok" ]; then json_str "$last_ok"; else printf 'null'; fi)" "$(json_str "$2")"
    printf '"snapshot": %s, "snapshots": %s, "dest": %s}\n' \
      "$(json_str "${3:-}")" "${4:-0}" "$(json_str "$BACKUP_DIR")"
  } > "$STATUS.tmp"
  mv "$STATUS.tmp" "$STATUS"
}

on_error() {
  local code=$?
  trap - ERR
  log "실패: '$STEP' 단계 (종료 코드 $code)"
  write_status false "'$STEP' 단계에서 실패했어요. 맥미니 로그: ~/Library/Logs/wine-diary/backup.log" || true
  rm -rf "$WORK"
  exit "$code"
}
trap on_error ERR

log "백업 시작 → $BACKUP_DIR"

STEP="iCloud Drive 확인"
if [ ! -d "$(dirname "$BACKUP_DIR")" ]; then
  log "백업 위치의 상위 폴더가 없습니다: $(dirname "$BACKUP_DIR") (맥미니에서 iCloud Drive가 켜져 있는지 확인)"
  false
fi
mkdir -p "$BACKUP_DIR/db" "$BACKUP_DIR/files" "$WORK"

STEP="DB 스냅샷"
# .backup은 서버가 쓰는 중에도 안전하게 복사한다 (SQLite 온라인 백업)
sqlite3 "$DATA_DIR/wine.db" ".backup '$WORK/wine.db'"
# WAL 파일 없이 혼자 열리는 파일로 바꾼다 (복원할 때 파일 하나만 있으면 됨)
sqlite3 "$WORK/wine.db" "PRAGMA journal_mode=DELETE;" >/dev/null
check="$(sqlite3 "$WORK/wine.db" "PRAGMA integrity_check;")"
if [ "$check" != "ok" ]; then
  log "DB 검사 결과: $check"
  false
fi
tastings="$(sqlite3 "$WORK/wine.db" "SELECT count(*) FROM tasting;")"
snapshot="wine-$STAMP.db"
cp "$WORK/wine.db" "$BACKUP_DIR/db/.$snapshot.part"
mv "$BACKUP_DIR/db/.$snapshot.part" "$BACKUP_DIR/db/$snapshot"
rm -rf "$WORK"
log "DB 스냅샷: $snapshot (기록 ${tastings}개)"

STEP="사진·파일 복사"
rsync -a \
  --exclude 'wine.db' --exclude 'wine.db-*' --exclude 'backups/' \
  --exclude 'backup-status.json*' --exclude '*.part' \
  "$DATA_DIR/" "$BACKUP_DIR/files/"
log "파일 복사: $(du -sh "$BACKUP_DIR/files" | awk '{print $1}')"

STEP="오래된 스냅샷 정리"
find "$BACKUP_DIR/db" -name 'wine-*.db' -type f -mtime +"$KEEP_DAYS" -print -delete | sed 's/^/지움: /'
snapshots="$(find "$BACKUP_DIR/db" -name 'wine-*.db' -type f | wc -l | tr -d ' ')"

write_status true "기록 ${tastings}개를 백업했어요. 스냅샷 ${snapshots}개 보관 중." "$snapshot" "$snapshots"
log "백업 완료 (스냅샷 ${snapshots}개)"
