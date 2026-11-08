"""서버 설정. server/.env 와 환경 변수에서 읽는다 (API 키 같은 비밀 값은 여기서 출력하지 않는다)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = SERVER_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # DB, 사진, 녹음이 저장되는 곳. git 저장소 바깥에 둔다.
    data_dir: Path = Path("~/wine-diary-data")
    # 빌드된 웹앱 (npm run build 결과)
    web_dist: Path = REPO_DIR / "web" / "dist"
    # 업로드 한 건의 최대 크기
    max_upload_mb: int = 25

    # AI 제공자: openai | claude | fake,  받아쓰기: mlx | fake
    # 실제 제공자는 M3에서 연결한다. 연결되지 않은 작업은 대기열에서 기다린다.
    ai_provider: str = "fake"
    transcriber: str = "fake"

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
