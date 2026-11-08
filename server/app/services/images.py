"""사진 처리: 방향 바로잡기 → 메타데이터(위치 정보 포함) 제거 → 본 이미지·썸네일 JPEG 저장."""

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener()  # 아이폰 HEIC 사진도 열 수 있게

MAIN_MAX_SIDE = 2048
THUMB_MAX_SIDE = 400


class NotAnImageError(ValueError):
    pass


@dataclass
class ProcessedPhoto:
    width: int
    height: int
    bytes: int


def process_photo(source: BinaryIO | Path, main_dst: Path, thumb_dst: Path) -> ProcessedPhoto:
    try:
        with Image.open(source) as opened:
            # EXIF 방향 정보대로 실제 픽셀을 돌린 뒤 RGB로 바꾼다
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise NotAnImageError("이미지 파일이 아닙니다") from exc

    main = image.copy()
    main.thumbnail((MAIN_MAX_SIDE, MAIN_MAX_SIDE), Image.Resampling.LANCZOS)
    thumb = main.copy()
    thumb.thumbnail((THUMB_MAX_SIDE, THUMB_MAX_SIDE), Image.Resampling.LANCZOS)

    written: list[Path] = []
    try:
        for img, dst, quality in ((main, main_dst, 85), (thumb, thumb_dst, 80)):
            dst.parent.mkdir(parents=True, exist_ok=True)
            # exif를 넘기지 않으므로 촬영 위치(GPS) 등 메타데이터가 모두 빠진다
            img.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)
            written.append(dst)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise

    return ProcessedPhoto(width=main.width, height=main.height, bytes=main_dst.stat().st_size)
