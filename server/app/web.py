"""빌드된 웹앱(web/dist) 제공. API·media 경로를 모두 등록한 뒤 마지막에 등록해야 한다."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse

mimetypes.add_type("application/manifest+json", ".webmanifest")

# 새 버전이 바로 반영되어야 하는 파일 (서비스 워커, 진입 페이지)
NO_CACHE_FILES = {"index.html", "sw.js", "registerSW.js", "manifest.webmanifest"}


def register_web(app: FastAPI, dist: Path) -> None:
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
            if dist.resolve() in candidate.parents and candidate.is_file():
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
