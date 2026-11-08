import json
import shutil
from pathlib import Path

from fastapi import APIRouter, Request
from sqlalchemy import text

from .. import APP_VERSION
from ..services.jobs import job_counts
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep

router = APIRouter(tags=["health"])


ICLOUD_MARKER = "com~apple~CloudDocs"


def backup_status(data_path: Path) -> dict | None:
    """ops/backup.sh가 남긴 마지막 백업 결과. 백업을 한 번도 안 했으면 None."""
    path = data_path / "backup-status.json"
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "at": None, "last_ok_at": None, "message": "백업 상태 파일을 읽지 못했어요.",
                "snapshots": 0, "location": None}
    dest = str(raw.get("dest") or "")
    # 맥미니의 전체 경로 대신 사람이 알아볼 위치만 보여 준다
    if ICLOUD_MARKER in dest:
        location = "iCloud Drive/" + dest.split(ICLOUD_MARKER, 1)[1].strip("/")
    else:
        location = Path(dest).name or None
    return {
        "ok": bool(raw.get("ok")),
        "at": raw.get("at"),
        "last_ok_at": raw.get("last_ok_at"),
        "message": raw.get("message"),
        "snapshots": int(raw.get("snapshots") or 0),
        "location": location,
    }


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


@router.get("/api/health")
def health(request: Request, session: SessionDep, settings: SettingsDep) -> dict:
    session.exec(text("SELECT 1"))  # type: ignore[call-overload]
    runner = request.app.state.runner
    providers = request.app.state.providers
    return {
        "status": "ok",
        "version": APP_VERSION,
        "time": utc_now().isoformat(timespec="seconds").replace("+00:00", "Z"),
        "data_dir_writable": _writable(settings.data_path),
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "web_built": (settings.web_dist / "index.html").is_file(),
        "ai_provider": providers.ai_provider,
        "ai_model": getattr(providers.label_reader, "model_name", None),
        "transcriber": providers.transcriber_name,
        "transcriber_model": getattr(providers.transcriber, "model_name", None),
        "ai_problems": providers.problems,
        # 지금 처리할 수 있는 작업 종류. 없는 종류는 대기열에서 기다린다.
        "job_handlers": sorted(runner.handlers),
        "jobs": job_counts(session),
        "backup": backup_status(settings.data_path),
    }
