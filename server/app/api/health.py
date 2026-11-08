import shutil
from pathlib import Path

from fastapi import APIRouter, Request
from sqlalchemy import text

from .. import APP_VERSION
from ..services.jobs import job_counts
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep

router = APIRouter(tags=["health"])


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
    }
