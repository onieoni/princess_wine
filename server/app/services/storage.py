"""media 폴더 안의 파일 위치. DB에는 media 폴더 기준 상대 경로를 저장한다."""

from datetime import datetime

MEDIA_URL_PREFIX = "/media/"
# 외부에 내보내도 되는 media 하위 폴더
PUBLIC_MEDIA_DIRS = ("photos", "thumbs", "voice")


def photo_rel_paths(photo_id: str, when: datetime) -> tuple[str, str]:
    month = f"{when:%Y/%m}"
    return f"photos/{month}/{photo_id}.jpg", f"thumbs/{month}/{photo_id}.jpg"


def voice_rel_path(voice_id: str, extension: str, when: datetime) -> str:
    return f"voice/{when:%Y/%m}/{voice_id}{extension}"


def media_url(rel_path: str | None) -> str | None:
    return f"{MEDIA_URL_PREFIX}{rel_path}" if rel_path else None
