"""M4 화면에 필요한 API: 와인 직접 입력, 기록 삭제, 다시 정리, 실패 작업 재시도."""

from sqlmodel import Session, select

from app.models import Job, Wine
from conftest import make_jpeg, new_id


def run_all(runner):
    while runner.run_once():
        pass


def upload_photo(client, tid):
    return client.put(f"/api/photos/{new_id()}", data={"tasting_id": tid},
                      files={"file": ("IMG.jpg", make_jpeg(800, 600), "image/jpeg")}).json()


# --- 와인 직접 입력 ---
def test_put_wine_creates_then_links(client):
    wid, tid = new_id(), new_id()
    res = client.put(f"/api/wines/{wid}", json={"name": " 샤토 테스트 ", "vintage": 2019, "type": "red"})
    assert res.status_code == 201
    assert res.json()["id"] == wid and res.json()["name"] == "샤토 테스트"
    body = client.put(f"/api/tastings/{tid}", json={"wine_id": wid}).json()
    assert body["wine"]["id"] == wid


def test_put_wine_requires_name_and_returns_existing_match(client):
    assert client.put(f"/api/wines/{new_id()}", json={"vintage": 2019}).status_code == 422
    first = client.put(f"/api/wines/{new_id()}", json={"name": "Margaux", "producer": "Château Margaux", "vintage": 2015})
    again = client.put(f"/api/wines/{new_id()}", json={"name": "margaux", "producer": "chateau margaux", "vintage": 2015})
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]  # 같은 와인이면 기존 것을 돌려줌


def test_wine_detail_has_tasting_profiles_and_cover(client, runner):
    """와인 상세(M6): 시음마다 맛 수치·향이 있고, 대표 사진 원본 주소가 있다."""
    first, second = new_id(), new_id()
    upload_photo(client, first)
    run_all(runner)  # 라벨 인식 → 와인 연결, 대표 사진
    wine_id = client.get(f"/api/tastings/{first}").json()["wine"]["id"]
    client.put(f"/api/tastings/{first}", json={"acidity": 4, "aromas": ["체리"], "rating": 4.0})
    client.put(f"/api/tastings/{second}", json={"wine_id": wine_id, "acidity": 2, "food_pairing": "치즈"})

    wine = client.get(f"/api/wines/{wine_id}").json()
    assert wine["cover_url"].startswith("/media/photos/")
    assert wine["cover_thumb_url"].startswith("/media/thumbs/")
    by_id = {t["id"]: t for t in wine["tastings"]}
    assert (by_id[first]["acidity"], by_id[first]["aromas"], by_id[first]["rating"]) == (4, ["체리"], 4.0)
    assert (by_id[second]["acidity"], by_id[second]["food_pairing"]) == (2, "치즈")


def test_put_wine_updates_existing_id(client):
    wid = new_id()
    client.put(f"/api/wines/{wid}", json={"name": "A"})
    res = client.put(f"/api/wines/{wid}", json={"vintage": 2020})
    assert res.status_code == 200
    assert (res.json()["name"], res.json()["vintage"]) == ("A", 2020)


# --- 다시 정리, 재시도 ---
def test_restructure_needs_note(client, runner):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={})
    assert client.post(f"/api/tastings/{tid}/structure").status_code == 400
    client.put(f"/api/tastings/{tid}", json={"note": "체리 향"})
    run_all(runner)
    body = client.post(f"/api/tastings/{tid}/structure").json()
    assert [j["status"] for j in body["jobs"] if j["kind"] == "structure"] == ["done", "queued"]
    assert client.post(f"/api/tastings/{new_id()}/structure").status_code == 404


def test_retry_requeues_failed_jobs(client, app):
    tid = new_id()
    photo = upload_photo(client, tid)
    with Session(app.state.engine) as session:
        job = session.exec(select(Job).where(Job.target_id == photo["id"])).one()
        job.status, job.attempts, job.last_error = "failed", 5, "시간 초과"
        session.commit()
    body = client.post(f"/api/tastings/{tid}/retry").json()
    assert sorted(j["status"] for j in body["jobs"]) == ["failed", "queued"]
    assert body["pending_jobs"] == 1
    # 이미 대기 중이면 또 만들지 않음
    assert len(client.post(f"/api/tastings/{tid}/retry").json()["jobs"]) == 2


# --- 기록 삭제 ---
def test_delete_tasting_removes_rows_files_and_jobs(client, runner, app, settings):
    tid = new_id()
    photo = upload_photo(client, tid)
    client.put(f"/api/tastings/{tid}", json={"note": "체리 향"})
    run_all(runner)
    wine_id = client.get(f"/api/tastings/{tid}").json()["wine"]["id"]
    files = [settings.media_path / photo["url"].removeprefix("/media/"),
             settings.media_path / photo["thumb_url"].removeprefix("/media/")]
    assert all(f.exists() for f in files)

    assert client.delete(f"/api/tastings/{tid}").status_code == 204
    assert client.get(f"/api/tastings/{tid}").status_code == 404
    assert not any(f.exists() for f in files)
    with Session(app.state.engine) as session:
        assert session.exec(select(Job)).all() == []
        wine = session.get(Wine, wine_id)
        assert wine is not None and wine.cover_photo_id is None  # 와인은 남고 대표 사진만 비움
    assert client.delete(f"/api/tastings/{tid}").status_code == 404


def test_delete_moves_wine_cover_to_other_tasting(client, runner, app):
    first, second = new_id(), new_id()
    upload_photo(client, first)
    run_all(runner)
    second_photo = upload_photo(client, second)
    run_all(runner)
    wine_id = client.get(f"/api/tastings/{first}").json()["wine"]["id"]
    assert client.get(f"/api/tastings/{second}").json()["wine"]["id"] == wine_id

    client.delete(f"/api/tastings/{first}")
    with Session(app.state.engine) as session:
        assert session.get(Wine, wine_id).cover_photo_id == second_photo["id"]
    assert [t["id"] for t in client.get(f"/api/wines/{wine_id}").json()["tastings"]] == [second]
