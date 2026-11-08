"""시음 기록 API: 만들기·고치기·검증·목록."""

from conftest import new_id


def test_put_creates_then_updates_only_sent_fields(client):
    tid = new_id()
    res = client.put(f"/api/tastings/{tid}", json={"rating": 4.0})
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "draft"
    assert body["rating"] == 4.0
    assert body["user_edited"] == ["rating"]
    assert body["tasted_at"].endswith("Z")

    res = client.put(f"/api/tastings/{tid}", json={"repurchase": "yes", "acidity": 4})
    assert res.status_code == 200
    body = res.json()
    assert body["rating"] == 4.0  # 보내지 않은 항목은 그대로
    assert body["repurchase"] == "yes"
    assert body["acidity"] == 4
    assert set(body["user_edited"]) == {"rating", "repurchase", "acidity"}


def test_price_band_is_saved_and_listed(client):
    tid = new_id()
    body = client.put(f"/api/tastings/{tid}", json={"price_band": "10k_30k"}).json()
    assert body["price_band"] == "10k_30k"
    assert body["user_edited"] == ["price_band"]
    listed = client.get("/api/tastings").json()["items"]
    assert [t["price_band"] for t in listed if t["id"] == tid] == ["10k_30k"]
    assert client.put(f"/api/tastings/{tid}", json={"price_band": None}).json()["price_band"] is None


def test_put_is_idempotent(client):
    tid = new_id()
    payload = {"rating": 3.5, "aromas": ["체리", " 체리 ", "오크"], "tasted_at": "2026-11-07T20:30:00+09:00"}
    first = client.put(f"/api/tastings/{tid}", json=payload).json()
    second = client.put(f"/api/tastings/{tid}", json=payload).json()
    for key in ("rating", "aromas", "tasted_at", "user_edited"):
        assert first[key] == second[key]
    assert first["aromas"] == ["체리", "오크"]
    assert first["tasted_at"] == "2026-11-07T11:30:00Z"  # UTC로 저장


def test_rating_must_be_half_steps(client):
    for bad in (0, 0.3, 4.25, 5.5, -1):
        assert client.put(f"/api/tastings/{new_id()}", json={"rating": bad}).status_code == 422
    for good in (0.5, 1, 4.5, 5):
        assert client.put(f"/api/tastings/{new_id()}", json={"rating": good}).status_code == 201


def test_taste_levels_and_enums_are_validated(client):
    assert client.put(f"/api/tastings/{new_id()}", json={"acidity": 0}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"tannin": 6}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"repurchase": "sure"}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"price_band": "20000"}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"status": "done"}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"unknown": 1}).status_code == 422
    assert client.put(f"/api/tastings/{new_id()}", json={"tasted_at": "2026-11-07T20:30:00"}).status_code == 422


def test_cannot_clear_required_fields(client):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={})
    for name in ("status", "tasted_at", "aromas"):
        assert client.put(f"/api/tastings/{tid}", json={name: None}).status_code == 422


def test_complete_requires_rating(client):
    tid = new_id()
    assert client.put(f"/api/tastings/{tid}", json={"status": "complete"}).status_code == 422
    assert client.get(f"/api/tastings/{tid}").status_code == 404  # 실패한 요청은 저장되지 않음
    res = client.put(f"/api/tastings/{tid}", json={"status": "complete", "rating": 4.5})
    assert res.status_code == 201
    assert res.json()["status"] == "complete"


def test_unknown_wine_id_rejected(client):
    assert client.put(f"/api/tastings/{new_id()}", json={"wine_id": new_id()}).status_code == 404


def test_get_missing_and_invalid_id(client):
    assert client.get(f"/api/tastings/{new_id()}").status_code == 404
    assert client.get("/api/tastings/not-a-uuid").status_code == 422


def test_list_is_newest_first_with_cursor_pages(client):
    ids = []
    for day in range(1, 6):
        tid = new_id()
        ids.append(tid)
        client.put(f"/api/tastings/{tid}", json={"tasted_at": f"2026-11-0{day}T12:00:00Z", "rating": 3})
    expected = list(reversed(ids))

    seen, cursor, pages = [], None, 0
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/tastings", params=params).json()
        seen += [item["id"] for item in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == expected
    assert pages == 3


def test_list_filters_by_status_and_rejects_bad_cursor(client):
    draft, done = new_id(), new_id()
    client.put(f"/api/tastings/{draft}", json={})
    client.put(f"/api/tastings/{done}", json={"rating": 4, "status": "complete"})
    drafts = client.get("/api/tastings", params={"status": "draft"}).json()["items"]
    assert [t["id"] for t in drafts] == [draft]
    assert client.get("/api/tastings", params={"cursor": "%%%"}).status_code == 400
