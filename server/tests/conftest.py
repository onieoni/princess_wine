import io
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    # 실제 server/.env 는 읽지 않고, 가짜 AI로 전체 흐름을 돌린다. 작업자 스레드는 끄고 테스트가 직접 실행한다.
    return Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        web_dist=tmp_path / "dist",
        max_upload_mb=1,
        ai_provider="fake",
        transcriber="fake",
        worker_enabled=False,
    )


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:  # lifespan 실행 → 마이그레이션 적용
        yield test_client


@pytest.fixture
def runner(app):
    return app.state.runner


@pytest.fixture
def built_web(settings):
    dist = settings.web_dist
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>와인일기</title>", encoding="utf-8")
    (dist / "sw.js").write_text("// sw", encoding="utf-8")
    (dist / "manifest.webmanifest").write_text("{}", encoding="utf-8")
    (dist / "assets" / "app-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "icons").mkdir()
    (dist / "icons" / "icon-192.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    return dist


def new_id() -> str:
    return str(uuid.uuid4())


def make_jpeg(width=3000, height=2000, orientation: int | None = None, gps: bool = False) -> bytes:
    image = Image.new("RGB", (width, height), (120, 30, 40))
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    if gps:
        gps_ifd = exif.get_ifd(0x8825)
        gps_ifd[1] = "N"
        gps_ifd[2] = (37.0, 30.0, 0.0)
        gps_ifd[3] = "E"
        gps_ifd[4] = (127.0, 0.0, 0.0)
    buf = io.BytesIO()
    image.save(buf, "JPEG", exif=exif, quality=90)
    return buf.getvalue()


M4A_BYTES = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 200
