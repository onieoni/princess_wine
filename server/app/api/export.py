"""데이터 내보내기 (3단계 M15). 규칙은 services/export.py."""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlmodel import select
from starlette.background import BackgroundTask

from ..models import CellarItem, Photo, Tasting, Wine
from ..services.export import build_export
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep

router = APIRouter(prefix="/api/export", tags=["export"])

TzOffset = Annotated[int, Query(ge=-720, le=840)]  # 폰의 시간대: UTC보다 몇 분 빠른지 (한국 540)


@router.get("/info")
def export_info(session: SessionDep) -> dict:
    """내보내기 전에 보여 줄 개수와 사진 크기."""
    count = lambda model: session.exec(select(func.count()).select_from(model)).one()  # noqa: E731
    return {
        "tastings": count(Tasting),
        "wines": count(Wine),
        "cellar": count(CellarItem),
        "photos": count(Photo),
        "photo_bytes": session.exec(select(func.coalesce(func.sum(Photo.bytes), 0))).one(),
    }


@router.get(".zip", response_class=FileResponse)
def export_zip(session: SessionDep, settings: SettingsDep, photos: bool = False, tz_offset: TzOffset = 540) -> FileResponse:
    """기록·와인·셀러 CSV (+ 사진)를 zip으로. 임시 파일로 만들어 보내고 다 보내면 지운다."""
    tmp_dir = settings.data_path / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out = tmp_dir / f"export-{uuid.uuid4()}.zip"
    try:
        build_export(session, settings.media_path, out, include_photos=photos, tz_offset_min=tz_offset)
    except Exception:
        out.unlink(missing_ok=True)
        raise
    day = (utc_now() + timedelta(minutes=tz_offset)).strftime("%Y%m%d")
    name = f"wine-diary-{day}{'-photos' if photos else ''}.zip"
    return FileResponse(out, media_type="application/zip", filename=name,
                        headers={"Cache-Control": "no-store"}, background=BackgroundTask(out.unlink, missing_ok=True))
