"""M1 검증용 업로드 (폰 카메라·마이크 확인 화면에서 사용). M4에서 실제 기록 화면으로 바꿀 때 지운다."""

import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..media_probe import extension_for, probe_duration, sniff_format
from .deps import SettingsDep

router = APIRouter(tags=["m1-test"])

UPLOAD_KINDS = {"photo", "audio"}
CHUNK = 1024 * 1024


@router.post("/api/test-upload")
async def test_upload(settings: SettingsDep, kind: str = Form(...), file: UploadFile = File(...)) -> dict:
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
