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
