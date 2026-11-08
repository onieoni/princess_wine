"""상태 확인, 웹앱 제공."""


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data_dir_writable"] is True
    assert body["web_built"] is False
    assert body["job_handlers"] == ["label", "structure", "transcribe"]
    assert body["jobs"] == {}
    assert body["backup"] is None  # 아직 백업한 적 없음


def test_health_shows_backup_status_without_full_path(client, settings):
    status = settings.data_path / "backup-status.json"
    status.write_text(
        '{"ok": false, "at": "2026-11-09T03:00:05Z", "last_ok_at": "2026-11-08T03:00:04Z", '
        '"message": "\'DB 스냅샷\' 단계에서 실패했어요.", "snapshot": "", "snapshots": 3, '
        '"dest": "/Users/someone/Library/Mobile Documents/com~apple~CloudDocs/WineDiaryBackup"}',
        encoding="utf-8",
    )
    backup = client.get("/api/health").json()["backup"]
    assert backup == {
        "ok": False, "at": "2026-11-09T03:00:05Z", "last_ok_at": "2026-11-08T03:00:04Z",
        "message": "'DB 스냅샷' 단계에서 실패했어요.", "snapshots": 3, "location": "iCloud Drive/WineDiaryBackup",
    }
    status.write_text("{깨진 파일", encoding="utf-8")
    assert client.get("/api/health").json()["backup"]["ok"] is False


def test_health_without_ai_providers_has_no_handlers(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    settings = settings.model_copy(update={"ai_provider": "openai", "transcriber": "nope"})
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/health").json()
    assert body["ai_provider"] == "openai"
    assert body["job_handlers"] == []
    assert any("OPENAI_API_KEY" in p for p in body["ai_problems"])
    assert "sk-" not in str(body)


def test_unknown_api_returns_404(client):
    assert client.get("/api/nope").status_code == 404
    assert client.post("/api/nope").status_code == 404
    assert client.post("/api/test-upload").status_code == 404  # M1 검증용 업로드는 지움


def test_web_not_built_returns_503(client):
    assert client.get("/").status_code == 503


def test_web_serves_index_and_spa_fallback(client, built_web):
    for path in ("/", "/wines/123"):
        res = client.get(path)
        assert res.status_code == 200
        assert "와인일기" in res.text
        assert res.headers["cache-control"] == "no-cache"


def test_web_cache_headers(client, built_web):
    assert client.get("/sw.js").headers["cache-control"] == "no-cache"
    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    assert "immutable" in client.get("/assets/app-abc123.js").headers["cache-control"]
    assert "cache-control" not in client.get("/icons/icon-192.png").headers


def test_web_missing_file_is_404_not_index(client, built_web):
    assert client.get("/assets/missing.js").status_code == 404


def test_web_blocks_path_traversal(client, built_web, settings):
    (settings.web_dist.parent / "secret.txt").write_text("secret", encoding="utf-8")
    assert "secret" not in client.get("/..%2Fsecret.txt").text
