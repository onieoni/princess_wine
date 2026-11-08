"""사진·썸네일·녹음 파일 제공. media 폴더의 정해진 하위 폴더만 내보낸다 (DB 파일 등은 막음)."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..services.storage import PUBLIC_MEDIA_DIRS
from .deps import SettingsDep

router = APIRouter(tags=["media"])


@router.get("/media/{rel_path:path}", include_in_schema=False)
def get_media(rel_path: str, settings: SettingsDep) -> FileResponse:
    root = settings.media_path.resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(404)
    if target.relative_to(root).parts[0] not in PUBLIC_MEDIA_DIRS:
        raise HTTPException(404)
    # 파일 이름이 UUID라 내용이 바뀌지 않으므로 오래 캐시해도 된다
    return FileResponse(target, headers={"Cache-Control": "private, max-age=31536000, immutable"})
