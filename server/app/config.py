"""서버 설정. server/.env 와 환경 변수에서 읽는다 (API 키 같은 비밀 값은 여기서 출력하지 않는다)."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = SERVER_DIR.parent

DEFAULT_OPENAI_MODEL = "gpt-5.4-mini"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,  # .env 에 "OPENAI_MODEL=" 처럼 비어 있으면 기본값 사용
    )

    # DB, 사진, 녹음이 저장되는 곳. git 저장소 바깥에 둔다.
    data_dir: Path = Path("~/wine-diary-data")
    # 빌드된 웹앱 (npm run build 결과)
    web_dist: Path = REPO_DIR / "web" / "dist"
    # 업로드 한 건의 최대 크기
    max_upload_mb: int = 25

    # AI 제공자: openai | fake,  받아쓰기: mlx | fake
    # 쓸 수 없는 제공자(키 없음, 맥이 아님 등)의 작업은 실패하지 않고 대기열에서 기다린다.
    ai_provider: str = "fake"
    transcriber: str = "fake"

    # OpenAI (값은 출력하지 않는다)
    openai_api_key: SecretStr | None = None
    openai_model: str = DEFAULT_OPENAI_MODEL
    openai_reasoning_effort: str = "low"  # 빈 값이면 보내지 않음 (추론 설정이 없는 모델용)
    openai_timeout_seconds: float = 90.0
    # 100만 토큰당 가격(USD). 넣으면 /api/ai-usage 에 예상 비용이 나온다.
    openai_price_input_per_1m: float | None = None
    openai_price_output_per_1m: float | None = None

    # Whisper (맥미니 mlx-whisper)
    whisper_model: str = "mlx-community/whisper-large-v3-turbo"

    # 백그라운드 작업 (라벨 인식, 받아쓰기, 맛 평가 정리)
    worker_enabled: bool = True
    job_poll_seconds: float = 2.0
    job_max_attempts: int = 5

    @property
    def data_path(self) -> Path:
        return self.data_dir.expanduser()

    @property
    def media_path(self) -> Path:
        return self.data_path / "media"

    @property
    def db_path(self) -> Path:
        return self.data_path / "wine.db"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
