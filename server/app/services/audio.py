"""녹음 처리: 형식 확인, Whisper 입력용 16kHz 모노 WAV 변환."""

import shutil
import subprocess
from pathlib import Path

# 아이폰: mp4(AAC), 안드로이드 Chrome: webm(Opus)
AUDIO_FORMATS = {"mp4", "m4a", "webm", "ogg", "wav"}


class AudioConversionError(RuntimeError):
    pass


def to_wav_16k_mono(source: Path, destination: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioConversionError("ffmpeg가 설치되어 있지 않습니다")
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-i", str(source), "-ar", "16000", "-ac", "1", str(destination)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if result.returncode != 0:
        raise AudioConversionError(f"ffmpeg 변환 실패: {result.stderr.strip()[:300]}")
