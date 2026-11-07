"""와인일기 API 서버 (M1: 상태 확인, 폰 업로드 검증, 웹앱 제공)."""

import mimetypes
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from . import APP_VERSION
from .config import Settings, get_settings
from .media_probe import extension_for, probe_duration, sniff_format

mimetypes.add_type("application/manifest+json", ".webmanifest")

# 새 버전이 바로 반영되어야 하는 파일 (서비스 워커, 진입 페이지)
NO_CACHE_FILES = {"index.html", "sw.js", "registerSW.js", "manifest.webmanifest"}
UPLOAD_KINDS = {"photo", "audio"}
CHUNK = 1024 * 1024


def _data_dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="wine-diary",
        version=APP_VERSION,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    dist = settings.web_dist

    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": APP_VERSION,
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "data_dir_writable": _data_dir_writable(settings.data_path),
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "web_built": (dist / "index.html").is_file(),
        }

    @app.post("/api/test-upload")
    async def test_upload(kind: str = Form(...), file: UploadFile = File(...)) -> dict:
        """M1 검증용: 폰에서 찍은 사진·녹음이 서버에 제대로 도착하는지 확인한다."""
        if kind not in UPLOAD_KINDS:
            raise HTTPException(400, f"kind는 {sorted(UPLOAD_KINDS)} 중 하나여야 합니다")

        target_dir = settings.data_path / "m1-test"
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp_path = target_dir / f".{stamp}-{uuid.uuid4().hex[:8]}.part"

        size = 0
        head = b""
        try:
            with tmp_path.open("wb") as out:
                while chunk := await file.read(CHUNK):
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(413, f"파일이 너무 큽니다 (최대 {settings.max_upload_mb}MB)")
                    if len(head) < 32:
                        head += chunk[: 32 - len(head)]
                    out.write(chunk)
        except HTTPException:
            tmp_path.unlink(missing_ok=True)
            raise

        if size == 0:
            tmp_path.unlink(missing_ok=True)
            raise HTTPException(400, "빈 파일입니다")

        fmt = sniff_format(head)
        final_path = target_dir / f"{stamp}-{kind}-{uuid.uuid4().hex[:8]}{extension_for(fmt)}"
        tmp_path.rename(final_path)

        return {
            "kind": kind,
            "received_bytes": size,
            "detected_format": fmt,
            "client_content_type": file.content_type,
            "client_filename": file.filename,
            "duration_sec": probe_duration(final_path) if kind == "audio" else None,
            "saved_as": final_path.name,
        }

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(rest: str) -> None:
        raise HTTPException(404, "없는 API입니다")

    @app.get("/{full_path:path}", include_in_schema=False)
    def web(full_path: str):
        index = dist / "index.html"
        if not index.is_file():
            return PlainTextResponse("웹앱이 아직 빌드되지 않았습니다 (web/dist 없음).", status_code=503)

        file = index
        if full_path:
            candidate = (dist / full_path).resolve()
            inside = dist.resolve() in candidate.parents
            if inside and candidate.is_file():
                file = candidate
            elif Path(full_path).suffix:
                # 파일처럼 보이는 경로(.js, .png 등)는 진입 페이지로 대신하지 않고 404
                raise HTTPException(404)

        rel_parts = file.resolve().relative_to(dist.resolve()).parts
        if file.name in NO_CACHE_FILES:
            headers = {"Cache-Control": "no-cache"}
        elif rel_parts[0] == "assets":
            # 빌드 결과물은 파일 이름에 해시가 붙어 있어 오래 캐시해도 안전
            headers = {"Cache-Control": "public, max-age=31536000, immutable"}
        else:
            headers = {}
        return FileResponse(file, headers=headers)

    return app


app = create_app()
