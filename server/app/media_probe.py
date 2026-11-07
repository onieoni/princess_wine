"""업로드된 파일의 실제 형식과 길이를 확인한다 (브라우저가 알려 주는 형식은 믿지 않는다)."""

import shutil
import subprocess
from pathlib import Path

EXTENSIONS = {
    "jpeg": ".jpg",
    "png": ".png",
    "webp": ".webp",
    "heic": ".heic",
    "mp4": ".mp4",
    "m4a": ".m4a",
    "webm": ".webm",
    "ogg": ".ogg",
    "wav": ".wav",
}


def sniff_format(head: bytes) -> str:
    """파일 앞부분(최소 12바이트)의 시그니처로 형식을 판별한다."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if head.startswith(b"OggS"):
        return "ogg"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"mif1", b"msf1"):
            return "heic"
        if brand in (b"M4A ", b"M4B "):
            return "m4a"
        return "mp4"
    return "unknown"


def extension_for(fmt: str) -> str:
    return EXTENSIONS.get(fmt, ".bin")


def probe_duration(path: Path) -> float | None:
    """ffprobe가 있으면 오디오·영상 길이(초)를 돌려준다. 알 수 없으면 None."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=10, check=False,
        )
        return round(float(result.stdout.strip()), 2)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None
