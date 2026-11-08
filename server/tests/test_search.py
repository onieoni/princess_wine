"""M9: 기록 검색·필터·정렬, 필터 목록."""

import pytest

from app.services.search import canon
from conftest import new_id


def wine(client, **fields):
    wid = new_id()
    client.put(f"/api/wines/{wid}", json=fields)
    return wid


def tasting(client, **fields):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json=fields)
    return tid


@pytest.fixture
def data(client):
    montes = wine(client, name="Alpha Cabernet Sauvignon", producer="Montes", vintage=2021, type="red",
                  country="Chile", region="콜차과 밸리", grapes=["Cabernet Sauvignon"])
    burgundy = wine(client, name="Bourgogne Pinot Noir", producer="Domaine X", vintage=2020, type="red",
                    country="프랑스", grapes=["피노 누아"])
    chablis = wine(client, name="Chablis", producer="Domaine Y", vintage=2022, type="white",
                   country="France", grapes=["샤르도네"])
    ids = {
        "montes": tasting(client, wine_id=montes, rating=4.0, note="블랙커런트와 오크 향, 타닌이 단단함",
                          aromas=["블랙커런트", "오크"], repurchase="yes", price_band="10k_30k",
                          tasted_at="2026-09-20T19:00:00+09:00"),
        "pinot": tasting(client, wine_id=burgundy, rating=4.5, note="체리 향이 좋고 산도가 높음", aromas=["체리"],
                         repurchase="maybe", price_band="30k_50k", tasted_at="2026-10-05T19:00:00+09:00"),
        "chablis": tasting(client, wine_id=chablis, rating=3.5, summary="미네랄, 굴이랑 잘 맞음",
                           food_pairing="굴", tasted_at="2026-11-01T19:00:00+09:00"),
        "draft": tasting(client, note="체리 맛 사탕 같음", tasted_at="2026-11-07T19:00:00+09:00"),
    }
    return ids


def ids_of(client, **params):
    body = client.get("/api/search", params=params).json()
    return [t["id"] for t in body["items"]]


def test_canon_groups_spellings():
    assert canon("까베르네 쇼비뇽") == canon("Cabernet Sauvignon") == "카베르네소비뇽"
    assert canon("피노 누아") == canon("Pinot Noir") == canon("피노누아르") == "피노누아"
    assert canon("France") == canon("프랑스")


def test_search_words_anywhere_ignoring_spaces_and_spelling(client, data):
    assert ids_of(client, q="체리") == [data["draft"], data["pinot"]]  # 두 글자 한국어, 메모·향 모두
    assert ids_of(client, q="블랙 커런트") == [data["montes"]]  # 띄어쓰기 무시
    assert ids_of(client, q="까베르네") == [data["montes"]]  # 영어 품종을 한국어 표기로
    assert ids_of(client, q="cab") == [data["montes"]]  # 영어 일부
    assert ids_of(client, q="프랑스 체리") == [data["pinot"]]  # 낱말 모두
    assert ids_of(client, q="굴") == [data["chablis"]]  # 음식·총평
    assert ids_of(client, q="콜차과") == [data["montes"]]  # 산지
    assert ids_of(client, q="없는말") == []


def test_filters_combine(client, data):
    assert ids_of(client, type="red") == [data["pinot"], data["montes"]]
    assert ids_of(client, type="red", rating_min=4.5) == [data["pinot"]]
    assert ids_of(client, country="France") == [data["chablis"], data["pinot"]]  # 'France'와 '프랑스'를 묶음
    assert ids_of(client, grape="Pinot Noir") == [data["pinot"]]
    assert ids_of(client, repurchase=["yes", "maybe"]) == [data["pinot"], data["montes"]]
    assert ids_of(client, price_band="30k_50k") == [data["pinot"]]
    assert ids_of(client, **{"from": "2026-10-01T00:00:00+09:00", "to": "2026-11-02T00:00:00+09:00"}) == [
        data["chablis"], data["pinot"],
    ]
    assert ids_of(client, q="체리", type="white") == []


def test_sort_by_rating_and_paging(client, data):
    assert ids_of(client, sort="rating") == [data["pinot"], data["montes"], data["chablis"], data["draft"]]
    first = client.get("/api/search", params={"sort": "rating", "limit": 3}).json()
    assert (first["total"], first["next_offset"]) == (4, 3)
    rest = client.get("/api/search", params={"sort": "rating", "limit": 3, "offset": 3}).json()
    assert [t["id"] for t in rest["items"]] == [data["draft"]] and rest["next_offset"] is None


def test_facets_only_existing_values_with_counts(client, data):
    body = client.get("/api/facets").json()
    assert [(f["key"], f["label"], f["count"]) for f in body["types"]] == [("red", "레드", 2), ("white", "화이트", 1)]
    countries = {f["label"]: f["count"] for f in body["countries"]}
    assert countries == {"프랑스": 2, "칠레": 1}  # 한국어 이름으로 (Chile만 있어도 '칠레')
    grapes = {f["key"]: f["label"] for f in body["grapes"]}
    assert grapes[canon("피노 누아")] == "피노 누아"
    assert ["까베르네", "카베르네"] in body["aliases"]


def test_search_validation(client):
    assert client.get("/api/search", params={"sort": "price"}).status_code == 422
    assert client.get("/api/search", params={"rating_min": 6}).status_code == 422
    assert client.get("/api/search", params={"from": "2026-10-01"}).status_code == 422  # 시간대 필요
