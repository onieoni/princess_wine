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

    @property
    def data_path(self) -> Path:
        return self.data_dir.expanduser()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
