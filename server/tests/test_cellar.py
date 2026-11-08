"""M11: 셀러 — 추가·수정·삭제, 병 사진 라벨 인식, 마시기로 시작한 기록, 와인 정리, 마이그레이션."""

from sqlalchemy import text
from sqlmodel import Session, func, select

from alembic import command
from app.db import alembic_config, make_engine, migrate
from app.models import Photo, Wine
from conftest import make_jpeg, new_id


def run_all(runner):
    while runner.run_once():
        pass


def upload(client, photo_id=None, **owner):
    return client.put(f"/api/photos/{photo_id or new_id()}", data=owner,
                      files={"file": ("IMG.jpg", make_jpeg(800, 600), "image/jpeg")})


def test_put_creates_then_updates_only_sent_fields(client):
    cid, wid = new_id(), new_id()
    client.put(f"/api/wines/{wid}", json={"name": "Montes Alpha"})
    res = client.put(f"/api/cellar/{cid}", json={"wine_id": wid, "quantity": 2, "price_krw": 25000,
                                                  "shop": " 와인앤모어 ", "purchased_on": "2026-11-01"})
    assert res.status_code == 201
    body = res.json()
    assert (body["quantity"], body["price_krw"], body["shop"], body["purchased_on"]) == (2, 25000, "와인앤모어", "2026-11-01")
    assert body["wine"]["name"] == "Montes Alpha" and body["source"] == "manual"

    body = client.put(f"/api/cellar/{cid}", json={"quantity": 1}).json()
    assert (body["quantity"], body["price_krw"]) == (1, 25000)  # 보내지 않은 항목은 그대로
    assert [i["id"] for i in client.get("/api/cellar").json()] == [cid]


def test_validation(client):
    assert client.put(f"/api/cellar/{new_id()}", json={"quantity": -1}).status_code == 422
    assert client.put(f"/api/cellar/{new_id()}", json={"price_krw": -100}).status_code == 422
    assert client.put(f"/api/cellar/{new_id()}", json={"quantity": None}).status_code == 422
    assert client.put(f"/api/cellar/{new_id()}", json={"source": "gift"}).status_code == 422
    assert client.put(f"/api/cellar/{new_id()}", json={"wine_id": new_id()}).status_code == 404
    assert client.put(f"/api/cellar/{new_id()}", json={"unknown": 1}).status_code == 422
    assert client.get(f"/api/cellar/{new_id()}").status_code == 404


def test_bottle_photo_reads_label_and_links_wine(client, runner):
    cid = new_id()
    client.put(f"/api/cellar/{cid}", json={"quantity": 3, "source": "photo"})
    photo = upload(client, cellar_item_id=cid)
    assert photo.status_code == 201 and photo.json()["cellar_item_id"] == cid
    assert client.get(f"/api/cellar/{cid}").json()["pending_jobs"] == 1

    run_all(runner)  # 가짜 라벨 인식 → '테스트 와인'
    item = client.get(f"/api/cellar/{cid}").json()
    assert item["wine"]["name"] == "테스트 와인"
    assert item["thumb_url"] == photo.json()["thumb_url"]
    assert (item["pending_jobs"], item["jobs"][0]["status"]) == (0, "done")
    wine = client.get(f"/api/wines/{item['wine']['id']}").json()
    assert wine["cellar_quantity"] == 3


def test_photo_before_item_creates_photo_item(client):
    cid = new_id()
    assert upload(client, cellar_item_id=cid).status_code == 201
    item = client.get(f"/api/cellar/{cid}").json()
    assert (item["source"], item["quantity"]) == ("photo", 1)


def test_photo_needs_exactly_one_owner(client):
    assert upload(client).status_code == 422
    assert upload(client, tasting_id=new_id(), cellar_item_id=new_id()).status_code == 422
    # 같은 사진 ID를 다른 곳에 쓰면 거절
    pid, cid = new_id(), new_id()
    assert upload(client, pid, cellar_item_id=cid).status_code == 201
    assert upload(client, pid, cellar_item_id=cid).status_code == 200  # 다시 보내도 같은 결과
    assert upload(client, pid, tasting_id=new_id()).status_code == 409


def test_drink_links_tasting_and_detail_shows_it(client):
    cid, wid, tid = new_id(), new_id(), new_id()
    client.put(f"/api/wines/{wid}", json={"name": "G7"})
    client.put(f"/api/cellar/{cid}", json={"wine_id": wid, "quantity": 2, "price_krw": 18000})
    # 폰이 하는 '마시기': 그 와인·셀러 항목에 연결된 새 기록 + 수량 1 줄이기
    body = client.put(f"/api/tastings/{tid}", json={"wine_id": wid, "cellar_item_id": cid, "price_band": "10k_30k",
                                                    "rating": 4.0}).json()
    assert body["cellar_item_id"] == cid
    client.put(f"/api/cellar/{cid}", json={"quantity": 1})

    item = client.get(f"/api/cellar/{cid}").json()
    assert item["quantity"] == 1
    assert [t["id"] for t in item["drunk"]] == [tid]
    assert (item["wine_stats"]["count"], item["wine_stats"]["last_rating"]) == (1, 4.0)
    assert client.put(f"/api/tastings/{new_id()}", json={"cellar_item_id": new_id()}).status_code == 404


def test_delete_keeps_tastings_and_cleans_label_wine(client, runner, app, settings):
    cid = new_id()
    upload(client, cellar_item_id=cid)
    run_all(runner)
    item = client.get(f"/api/cellar/{cid}").json()
    wine_id = item["wine"]["id"]
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"cellar_item_id": cid})  # 와인 없이 셀러에만 연결된 기록
    files = list(settings.media_path.rglob("*.jpg"))
    assert files

    assert client.delete(f"/api/cellar/{cid}").status_code == 204
    assert client.get(f"/api/cellar/{cid}").status_code == 404
    assert client.get(f"/api/tastings/{tid}").json()["cellar_item_id"] is None  # 기록은 남고 연결만 끊김
    assert client.get(f"/api/wines/{wine_id}").status_code == 404  # 라벨 인식이 만든 빈 와인은 정리
    assert not any(f.exists() for f in files)
    with Session(app.state.engine) as s:
        assert s.exec(select(func.count()).select_from(Photo)).one() == 0


def test_label_wine_in_cellar_is_not_cleaned_on_relink(client, runner, app):
    """기록을 다른 와인으로 옮겨도, 그 와인이 셀러에 있으면 지우지 않는다."""
    cid, tid = new_id(), new_id()
    upload(client, cellar_item_id=cid)
    upload(client, tasting_id=tid)
    run_all(runner)  # 둘 다 같은 '테스트 와인'
    wine_id = client.get(f"/api/cellar/{cid}").json()["wine"]["id"]
    other = new_id()
    client.put(f"/api/wines/{other}", json={"name": "다른 와인"})
    client.put(f"/api/tastings/{tid}", json={"wine_id": other})
    with Session(app.state.engine) as s:
        assert s.get(Wine, wine_id) is not None


def test_lookup_shows_cellar_quantity(client, runner):
    cid = new_id()
    upload(client, cellar_item_id=cid)
    run_all(runner)
    client.put(f"/api/cellar/{cid}", json={"quantity": 2})
    exact = client.post("/api/lookup", files={"file": ("x.jpg", make_jpeg(400, 300), "image/jpeg")}).json()["exact"]
    assert exact["cellar_quantity"] == 2


def test_migration_0006_keeps_photos_and_tastings(tmp_path):
    db = tmp_path / "wine.db"
    url = f"sqlite:///{db.as_posix()}"
    command.upgrade(alembic_config(url), "0005")
    engine = make_engine(db)
    now = "'2026-11-08 00:00:00'"
    with engine.begin() as conn:
        conn.execute(text(f"INSERT INTO tasting (id, status, tasted_at, aromas, user_edited, created_at, updated_at) "
                          f"VALUES ('t1', 'complete', {now}, '[]', '[]', {now}, {now})"))
        conn.execute(text(f"INSERT INTO photo (id, tasting_id, kind, path, thumb_path, width, height, bytes, created_at) "
                          f"VALUES ('p1', 't1', 'label', 'a.jpg', 'b.jpg', 1, 1, 1, {now})"))
    engine.dispose()
    migrate(url)
    engine = make_engine(db)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT tasting_id, cellar_item_id FROM photo")).one() == ("t1", None)
        assert conn.execute(text("SELECT cellar_item_id FROM tasting")).one() == (None,)
        try:  # 사진 주인은 둘 중 하나만
            conn.execute(text(f"INSERT INTO photo (id, kind, path, thumb_path, width, height, bytes, created_at) "
                              f"VALUES ('p2', 'label', 'a', 'b', 1, 1, 1, {now})"))
            raised = False
        except Exception:
            raised = True
        assert raised
