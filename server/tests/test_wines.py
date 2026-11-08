"""와인 조회·수정과 같은 와인 판정."""

from app.services.matching import match_key, normalize_text
from conftest import make_jpeg, new_id


def make_wine(client, runner):
    tid = new_id()
    client.put(f"/api/photos/{new_id()}", data={"tasting_id": tid},
               files={"file": ("IMG.jpg", make_jpeg(800, 600), "image/jpeg")})
    while runner.run_once():
        pass
    return client.get(f"/api/tastings/{tid}").json()["wine"]["id"], tid


def test_patch_wine_updates_fields(client, runner):
    wine_id, _ = make_wine(client, runner)
    res = client.patch(f"/api/wines/{wine_id}", json={
        "name": "  샤토 테스트 ", "vintage": 2019, "grapes": ["Merlot", " "], "type": "red",
    })
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "샤토 테스트"
    assert body["vintage"] == 2019
    assert body["grapes"] == ["Merlot"]
    assert body["producer"] == "Fake Winery"  # 보내지 않은 항목은 그대로


def test_patch_wine_validation(client, runner):
    wine_id, _ = make_wine(client, runner)
    assert client.patch(f"/api/wines/{wine_id}", json={"type": "beer"}).status_code == 422
    assert client.patch(f"/api/wines/{wine_id}", json={"vintage": 1500}).status_code == 422
    assert client.patch(f"/api/wines/{wine_id}", json={"abv": 99}).status_code == 422
    assert client.patch(f"/api/wines/{new_id()}", json={"name": "x"}).status_code == 404


def test_tasting_can_be_linked_to_existing_wine(client, runner):
    wine_id, _ = make_wine(client, runner)
    other = new_id()
    res = client.put(f"/api/tastings/{other}", json={"wine_id": wine_id, "rating": 4})
    assert res.json()["wine"]["id"] == wine_id
    assert len(client.get(f"/api/wines/{wine_id}").json()["tastings"]) == 2


def test_normalize_and_match_key():
    assert normalize_text("Château  Margaux!") == "chateau margaux"
    assert normalize_text("샤토 마고") == "샤토 마고"
    assert match_key("Château Margaux", "Margaux", 2015) == match_key("chateau margaux", "MARGAUX", 2015)
    assert match_key("A", "B", None).endswith("|nv")
    assert match_key("A", None, 2020) is None
    assert match_key("A", "B", 2019) != match_key("A", "B", 2020)
