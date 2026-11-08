"""맥미니 mlx-whisper 받아쓰기 (Apple Silicon 전용). 처음 쓸 때 모델(약 1.5GB)을 내려받는다."""

import tempfile
from pathlib import Path

from .ai import CallInfo
from .audio import to_wav_16k_mono

# 와인 용어를 더 잘 알아듣도록 주는 힌트
WINE_VOCAB_PROMPT = (
    "와인 테이스팅 메모. 타닌, 산도, 당도, 바디감, 피니시, 여운, 오크, 바닐라, 체리, 블랙커런트, "
    "자두, 가죽, 미네랄, 시트러스, 카베르네 소비뇽, 메를로, 피노 누아, 샤르도네, 소비뇽 블랑, 시라, 말벡."
)


class MlxTranscriber:
    provider_name = "mlx"

    def __init__(self, model: str) -> None:
        self.model_name = model

    def transcribe(self, audio_path: Path) -> tuple[str, CallInfo]:
        import mlx_whisper  # 맥에서만 설치되므로 여기서 불러온다

        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "audio.wav"
            to_wav_16k_mono(audio_path, wav)
            result = mlx_whisper.transcribe(
                str(wav),
                path_or_hf_repo=self.model_name,
                language="ko",
                initial_prompt=WINE_VOCAB_PROMPT,
                condition_on_previous_text=False,
                verbose=None,
            )
        text = str(result.get("text") or "").strip()
        return text, CallInfo(provider="mlx", model=self.model_name)
