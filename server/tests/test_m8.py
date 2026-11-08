"""M8: 재시음 매칭(비슷한 와인 찾기, 재시음 이력, 와인 옮기기)과 매장에서 찾아보기."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlmodel import Session, func, select

from alembic import command
from app.db import alembic_config, make_engine, migrate
from app.models import AiCall, Photo, Tasting, Wine
from app.services.matching import find_related
from conftest import make_jpeg, new_id


def run_all(runner):
    while runner.run_once():
        pass


@dataclass
class W:
    id: str
    name: str | None
    producer: str | None
    vintage: int | None


# --- 비슷한 와인 찾기 ---
def test_find_related_exact_ignores_spacing_case_and_accents():
    wines = [W("a", "G 7", "Del Pedregal", None), W("b", "Château Margaux", "Château Margaux", 2015)]
    assert find_related(wines, "DEL PEDREGAL", "g7", None).exact.id == "a"
    assert find_related(wines, "chateau margaux", "Chateau  Margaux", 2015).exact.id == "b"


def test_find_related_other_vintage_is_not_merged():
    wines = [W("v15", "Margaux", "Château Margaux", 2015), W("v16", "Margaux", "Château Margaux", 2016),
             W("nv", "Margaux", "Château Margaux", None)]
    related = find_related(wines, "Château Margaux", "Margaux", 2016)
    assert related.exact.id == "v16"
    assert [w.id for w in related.other_vintages] == ["v15", "nv"]  # 최근 빈티지 먼저, NV 마지막


def test_find_related_similar_names():
    wines = [
        W("alpha", "Montes Alpha Cabernet Sauvignon", "Montes", 2021),
        W("kor", "몬테스 알파 카베르네", None, 2021),
        W("other", "Casillero del Diablo", "Concha y Toro", 2021),
    ]
    similar = [w.id for w, _ in find_related(wines, "Montes", "Alpha Cabernet Sauvignon", 2021).similar]
    assert "alpha" in similar and "other" not in similar
    # 생산자를 못 읽었어도 한국어 이름이 포함 관계면 후보
    assert [w.id for w, _ in find_related(wines, None, "몬테스알파", 2021).similar] == ["kor"]
    # 관계없는 와인은 후보가 아님
    assert find_related(wines, "Penfolds", "Grange", 2018).similar == []


# --- 재시음 이력 ---
def test_tasting_detail_shows_previous_tastings_and_other_vintages(client):
    wid, other_vintage = new_id(), new_id()
    client.put(f"/api/wines/{wid}", json={"name": "Margaux", "producer": "Château Margaux", "vintage": 2016})
    client.put(f"/api/wines/{other_vintage}", json={"name": "Margaux", "producer": "Château Margaux", "vintage": 2015})
    first, second, old = new_id(), new_id(), new_id()
    client.put(f"/api/tastings/{first}", json={"wine_id": wid, "rating": 4.0, "tasted_at": "2026-08-12T19:00:00+09:00"})
    client.put(f"/api/tastings/{old}", json={"wine_id": other_vintage, "rating": 4.5, "tasted_at": "2026-05-01T19:00:00+09:00"})
    body = client.put(f"/api/tastings/{second}", json={"wine_id": wid, "tasted_at": "2026-11-08T19:00:00+09:00"}).json()

    history = body["wine_history"]
    assert history["others_count"] == 1 and history["previous_count"] == 1  # 이번이 2번째
    assert history["last"]["id"] == first and history["last"]["rating"] == 4.0
    assert history["last"]["tasted_at"] == "2026-08-12T10:00:00Z"
    assert [(v["id"], v["count"], v["last_rating"]) for v in history["other_vintages"]] == [(other_vintage, 1, 4.5)]

    earlier = client.get(f"/api/tastings/{first}").json()["wine_history"]
    assert (earlier["others_count"], earlier["previous_count"], earlier["last"]) == (1, 0, None)
    assert client.put(f"/api/tastings/{new_id()}", json={"rating": 3.0}).json()["wine_history"] is None


def test_list_wines_with_stats_most_recent_first(client):
    a, b, unused = new_id(), new_id(), new_id()
    client.put(f"/api/wines/{a}", json={"name": "A"})
    client.put(f"/api/wines/{b}", json={"name": "B"})
    client.put(f"/api/wines/{unused}", json={"name": "C"})
    client.put(f"/api/tastings/{new_id()}", json={"wine_id": a, "rating": 3.0, "tasted_at": "2026-01-01T00:00:00Z"})
    client.put(f"/api/tastings/{new_id()}", json={"wine_id": a, "rating": 4.0, "tasted_at": "2026-03-01T00:00:00Z"})
    client.put(f"/api/tastings/{new_id()}", json={"wine_id": b, "rating": 5.0, "tasted_at": "2026-02-01T00:00:00Z"})

    items = client.get("/api/wines").json()
    assert [i["name"] for i in items] == ["A", "B", "C"]
    assert (items[0]["count"], items[0]["avg_rating"], items[0]["last_rating"]) == (2, 3.5, 4.0)
    assert (items[2]["count"], items[2]["last_tasted_at"]) == (0, None)


def test_similar_endpoint_reasons(client):
    base, same, vintage, similar, unrelated = (new_id() for _ in range(5))
    client.put(f"/api/wines/{base}", json={"name": "G7", "producer": "Del Pedregal"})
    client.put(f"/api/wines/{same}", json={"name": "G 7", "producer": "del pedregal"})
    client.put(f"/api/wines/{vintage}", json={"name": "G7", "producer": "Del Pedregal", "vintage": 2022})
    client.put(f"/api/wines/{similar}", json={"name": "G7 Gran Reserva", "producer": "Del Pedregal"})
    client.put(f"/api/wines/{unrelated}", json={"name": "Grange", "producer": "Penfolds"})
    found = {c["wine"]["id"]: c["reason"] for c in client.get(f"/api/wines/{base}/similar").json()}
    assert found == {same: "same", vintage: "other_vintage", similar: "similar"}


# --- 다른 와인으로 옮기기 ---
def upload_label(client, tid):
    return client.put(f"/api/photos/{new_id()}", data={"tasting_id": tid},
                      files={"file": ("IMG.jpg", make_jpeg(800, 600), "image/jpeg")}).json()


def test_relink_deletes_empty_label_wine_and_moves_cover(client, runner, app):
    tid = new_id()
    photo = upload_label(client, tid)
    run_all(runner)  # 가짜 라벨 인식 → '테스트 와인' 자동 생성
    label_wine = client.get(f"/api/tastings/{tid}").json()["wine"]["id"]
    manual = new_id()
    client.put(f"/api/wines/{manual}", json={"name": "내가 아는 그 와인"})

    body = client.put(f"/api/tastings/{tid}", json={"wine_id": manual}).json()
    assert body["wine"]["id"] == manual
    assert client.get(f"/api/wines/{label_wine}").status_code == 404  # 빈 자동 생성 와인은 정리
    assert client.get(f"/api/wines/{manual}").json()["cover_thumb_url"] == photo["thumb_url"]

    # 직접 입력한 와인은 기록이 없어져도 남긴다
    client.put(f"/api/tastings/{tid}", json={"wine_id": None})
    assert client.get(f"/api/wines/{manual}").status_code == 200


def test_relink_keeps_label_wine_with_other_tastings(client, runner):
    first, second = new_id(), new_id()
    upload_label(client, first)
    upload_label(client, second)
    run_all(runner)  # 두 기록 모두 같은 '테스트 와인'
    wine_id = client.get(f"/api/tastings/{first}").json()["wine"]["id"]
    manual = new_id()
    client.put(f"/api/wines/{manual}", json={"name": "다른 와인"})
    client.put(f"/api/tastings/{first}", json={"wine_id": manual})
    assert client.get(f"/api/wines/{wine_id}").status_code == 200


# --- 매장에서 찾아보기 ---
def test_lookup_returns_my_ratings_without_saving_anything(client, runner, app, settings):
    tid = new_id()
    upload_label(client, tid)
    run_all(runner)
    client.put(f"/api/tastings/{tid}", json={"rating": 4.5, "summary": "맛있음", "status": "complete"})
    engine = app.state.engine

    def counts():
        with Session(engine) as s:
            return tuple(s.exec(select(func.count()).select_from(m)).one() for m in (Tasting, Photo, Wine))

    before = counts()
    res = client.post("/api/lookup", files={"file": ("shop.jpg", make_jpeg(800, 600), "image/jpeg")})
    assert res.status_code == 200
    body = res.json()
    assert body["label"]["name"] == "테스트 와인"
    exact = body["exact"]
    assert (exact["count"], exact["avg_rating"], exact["last_rating"]) == (1, 4.5, 4.5)
    assert exact["tastings"][0]["summary"] == "맛있음"
    assert counts() == before  # 아무것도 만들지 않음
    assert list((settings.data_path / "tmp").iterdir()) == []  # 임시 사진도 지움
    with Session(engine) as s:
        assert s.exec(select(func.count()).select_from(AiCall).where(AiCall.kind == "lookup")).one() == 1


def test_lookup_unknown_wine_and_bad_file(client):
    body = client.post("/api/lookup", files={"file": ("shop.jpg", make_jpeg(400, 300), "image/jpeg")}).json()
    assert body["label"]["name"] == "테스트 와인" and body["exact"] is None  # 처음 보는 와인
    bad = client.post("/api/lookup", files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 415


# --- 마이그레이션 0005 ---
def test_migration_marks_existing_wines_with_cover_as_label(tmp_path):
    db = tmp_path / "wine.db"
    url = f"sqlite:///{db.as_posix()}"
    command.upgrade(alembic_config(url), "0004")
    engine = make_engine(db)
    with engine.begin() as conn:
        for wid, cover in (("with-cover", "p1"), ("no-cover", None)):
            conn.execute(text(
                "INSERT INTO wine (id, name, grapes, cover_photo_id, created_at, updated_at) "
                "VALUES (:id, 'x', '[]', :cover, '2026-11-08 00:00:00', '2026-11-08 00:00:00')"
            ), {"id": wid, "cover": cover})
    engine.dispose()
    migrate(url)
    engine = make_engine(db)
    with engine.connect() as conn:
        rows = dict(conn.execute(text("SELECT id, source FROM wine")).all())
        assert rows == {"with-cover": "label", "no-cover": "manual"}
        conn.execute(text(
            "INSERT INTO ai_call (kind, target_id, provider, model, duration_ms, ok, created_at) "
            "VALUES ('lookup', 'x', 'fake', 'fake', 1, 1, '2026-11-08 00:00:00')"
        ))
