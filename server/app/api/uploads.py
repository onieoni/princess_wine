"""사진·녹음 업로드. ID는 폰이 만든 UUID이고, 같은 ID로 다시 올리면 처음 결과를 그대로 돌려준다."""

import shutil
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile

from ..media_probe import extension_for, probe_duration, sniff_format
from ..models import Photo, VoiceMemo
from ..schemas import PhotoOut, VoiceOut
from ..services.audio import AUDIO_FORMATS
from ..services.images import NotAnImageError, process_photo
from ..services.jobs import enqueue
from ..services.storage import photo_rel_paths, voice_rel_path
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep, wake_worker
from .serialize import photo_out, voice_out
from .tastings import ensure_tasting

router = APIRouter(prefix="/api", tags=["uploads"])


def _upload_size(file: UploadFile) -> int:
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    return size


def _check_size(size: int, max_bytes: int, max_mb: int) -> None:
    if size == 0:
        raise HTTPException(400, "빈 파일입니다")
    if size > max_bytes:
        raise HTTPException(413, f"파일이 너무 큽니다 (최대 {max_mb}MB)")


@router.put("/photos/{photo_id}", response_model=PhotoOut, status_code=201)
def upload_photo(
    photo_id: UUID,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    tasting_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    kind: Annotated[Literal["label", "bottle", "other"], Form()] = "label",
) -> PhotoOut:
    pid, tid = str(photo_id), str(tasting_id)
    existing = session.get(Photo, pid)
    if existing:
        if existing.tasting_id != tid:
            raise HTTPException(409, "다른 기록에 이미 쓰인 사진 ID입니다")
        response.status_code = 200
        return photo_out(existing)

    _check_size(_upload_size(file), settings.max_upload_bytes, settings.max_upload_mb)
    ensure_tasting(session, tid)

    main_rel, thumb_rel = photo_rel_paths(pid, utc_now())
    try:
        processed = process_photo(file.file, settings.media_path / main_rel, settings.media_path / thumb_rel)
    except NotAnImageError as exc:
        raise HTTPException(415, "이미지 파일이 아닙니다") from exc

    photo = Photo(
        id=pid, tasting_id=tid, kind=kind, path=main_rel, thumb_path=thumb_rel,
        width=processed.width, height=processed.height, bytes=processed.bytes,
    )
    session.add(photo)
    if kind == "label":
        enqueue(session, "label", pid, max_attempts=settings.job_max_attempts)
    session.commit()
    session.refresh(photo)
    wake_worker(request)
    return photo_out(photo)


@router.put("/voice/{voice_id}", response_model=VoiceOut, status_code=201)
def upload_voice(
    voice_id: UUID,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    tasting_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
) -> VoiceOut:
    vid, tid = str(voice_id), str(tasting_id)
    existing = session.get(VoiceMemo, vid)
    if existing:
        if existing.tasting_id != tid:
            raise HTTPException(409, "다른 기록에 이미 쓰인 녹음 ID입니다")
        response.status_code = 200
        return voice_out(existing)

    size = _upload_size(file)
    _check_size(size, settings.max_upload_bytes, settings.max_upload_mb)
    fmt = sniff_format(file.file.read(32))
    file.file.seek(0)
    if fmt not in AUDIO_FORMATS:
        raise HTTPException(415, "지원하지 않는 녹음 형식입니다")
    ensure_tasting(session, tid)

    rel = voice_rel_path(vid, extension_for(fmt), utc_now())
    destination = settings.media_path / rel
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as out:
        shutil.copyfileobj(file.file, out)

    memo = VoiceMemo(
        id=vid, tasting_id=tid, audio_path=rel, format=fmt, bytes=size,
        duration_sec=probe_duration(destination),
    )
    session.add(memo)
    enqueue(session, "transcribe", vid, max_attempts=settings.job_max_attempts)
    session.commit()
    session.refresh(memo)
    wake_worker(request)
    return voice_out(memo)
