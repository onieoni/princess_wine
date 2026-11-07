import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path):
    # 실제 server/.env 는 읽지 않는다
    return Settings(_env_file=None, data_dir=tmp_path / "data", web_dist=tmp_path / "dist", max_upload_mb=1)


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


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
