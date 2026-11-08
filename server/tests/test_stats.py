"""3단계 M13: 통계 (기간, 월별, 많이 마신 것, 평균 맛, 가격대별 별점, 가성비)."""

from datetime import UTC, date, datetime

from app.models import CellarItem, Tasting, Wine
from app.services.stats import chart_months, compute, period_start, price_band_of
from conftest import new_id

NOW = datetime(2026, 11, 8, 3, 0, tzinfo=UTC)  # 한국 시각 11월 8일 낮 12시
KST = 540


def w(**fields) -> Wine:
    return Wine(id=new_id(), **fields)


def t(wine: Wine | None, when: str, **fields) -> Tasting:
    return Tasting(id=new_id(), wine_id=wine.id if wine else None, tasted_at=datetime.fromisoformat(when), **fields)


def run(tastings, wines, cellar=(), period="all", now=NOW, tz=KST):
    return compute(list(tastings), {x.id: x for x in wines}, list(cellar), period, now, tz)


def test_period_and_months():
    today = date(2026, 11, 8)
    assert period_start("all", today) is None
    assert period_start("year", today) == date(2026, 1, 1)
    assert period_start("3m", today) == date(2026, 9, 1)
    assert period_start("3m", date(2026, 2, 3)) == date(2025, 12, 1)  # 해를 넘김
    assert chart_months("3m", today) == ["2026-09", "2026-10", "2026-11"]
    assert chart_months("year", today)[0] == "2026-01" and len(chart_months("year", today)) == 11
    assert chart_months("all", today) == [f"2025-{m:02d}" for m in range(12, 13)] + [f"2026-{m:02d}" for m in range(1, 12)]


def test_price_band_of():
    assert price_band_of(None) is None
    assert price_band_of(9_900) == "under_10k"
    assert price_band_of(10_000) == "10k_30k"
    assert price_band_of(29_999) == "10k_30k"
    assert price_band_of(50_000) == "50k_100k"
    assert price_band_of(100_000) == "over_100k"


def test_empty():
    stats = run([], [])
    assert stats.tastings == 0 and stats.avg_rating is None and stats.value == []
    assert [m.month for m in stats.months][-1] == "2026-11"
    assert all(b.count == 0 for b in stats.price_bands)


def test_counts_groups_and_taste():
    montes = w(name="Alpha", type="red", country="Chile", grapes=["Cabernet Sauvignon"])
    cab = w(name="Cab", type="red", country="칠레", grapes=["까베르네 쇼비뇽", "메를로"])
    chablis = w(name="Chablis", type="white", country="France", grapes=["샤르도네"])
    tastings = [
        t(montes, "2026-10-01T20:00:00+09:00", rating=4.0, repurchase="yes", acidity=4, tannin=4),
        t(montes, "2026-11-02T20:00:00+09:00", rating=3.0, repurchase="no", acidity=2),
        t(cab, "2026-11-05T20:00:00+09:00", rating=4.5, repurchase="yes", status="complete"),
        t(chablis, "2026-11-06T20:00:00+09:00"),  # 별점·재구매 없음
        t(None, "2026-11-07T20:00:00+09:00", rating=5.0),  # 와인 정보 없음 → 빼고 개수만
    ]
    stats = run(tastings, [montes, cab, chablis])
    assert stats.tastings == 4 and stats.no_wine == 1
    assert stats.rated == 3 and stats.avg_rating == round((4.0 + 3.0 + 4.5) / 3, 2)
    assert stats.wines == 3
    assert (stats.repurchase_yes, stats.repurchase_answered) == (2, 3)
    # 종류: key는 검색 필터 값, 이름은 한국어
    assert [(g.key, g.label, g.count) for g in stats.types] == [("red", "레드", 3), ("white", "화이트", 1)]
    # 국가: Chile와 칠레를 한 묶음으로, 이름은 한국어
    assert [(g.label, g.count) for g in stats.countries] == [("칠레", 3), ("프랑스", 1)]
    assert stats.countries[0].avg_rating == round((4.0 + 3.0 + 4.5) / 3, 2)
    # 품종: 표기가 달라도 묶고(카베르네 소비뇽 3번), 블렌드는 품종마다 센다
    assert [(g.label, g.count) for g in stats.grapes][0] == ("까베르네 쇼비뇽", 3)
    assert {g.label for g in stats.grapes} == {"까베르네 쇼비뇽", "메를로", "샤르도네"}
    # 평균 맛: 값이 있는 기록만
    assert stats.taste["acidity"] == 3.0 and stats.taste["tannin"] == 4.0 and stats.taste["body"] is None
    assert stats.taste_count == 2


def test_period_filter_uses_phone_timezone():
    wine = w(name="A", type="red")
    tastings = [
        t(wine, "2026-08-31T23:30:00+09:00", rating=3.0),  # 한국 날짜로 8월 → 최근 3개월(9월~)에서 빠짐
        t(wine, "2026-09-01T00:30:00+09:00", rating=4.0),  # UTC로는 8월 31일이지만 한국 날짜로 9월
        t(wine, "2025-12-25T20:00:00+09:00", rating=5.0),  # 작년
    ]
    assert run(tastings, [wine], period="3m").tastings == 1
    assert run(tastings, [wine], period="year").tastings == 2
    stats = run(tastings, [wine], period="all")
    assert stats.tastings == 3
    months = {m.month: m.count for m in stats.months}
    assert months["2026-08"] == 1 and months["2026-09"] == 1 and months["2025-12"] == 1
    # UTC로 나누면 9월 1일 기록이 8월로 들어간다
    utc = {m.month: m.count for m in run(tastings, [wine], tz=0).months}
    assert utc["2026-08"] == 2 and utc["2026-09"] == 0


def test_price_bands_use_tasting_band_then_cellar_price():
    a = w(name="A")
    b = w(name="B")
    c = w(name="C")
    linked = CellarItem(id=new_id(), wine_id=b.id, price_krw=45_000)
    other = CellarItem(id=new_id(), wine_id=c.id, price_krw=12_000)
    tastings = [
        t(a, "2026-11-01T20:00:00+09:00", rating=4.0, price_band="10k_30k"),
        t(b, "2026-11-02T20:00:00+09:00", rating=3.0, cellar_item_id=linked.id),  # 마시기로 이어진 셀러 가격
        t(c, "2026-11-03T20:00:00+09:00", rating=5.0),  # 그 와인의 셀러 가격
        t(a, "2026-11-04T20:00:00+09:00", rating=2.0),  # 가격 모름
    ]
    stats = run(tastings, [a, b, c], cellar=[linked, other])
    bands = {x.band: (x.count, x.avg_rating) for x in stats.price_bands}
    assert bands["10k_30k"] == (2, 4.5)
    assert bands["30k_50k"] == (1, 3.0)
    assert bands["under_10k"] == (0, None)
    assert stats.price_unknown == 1


def test_value_ranking_prefers_cellar_price_and_sorts_cheap_first():
    cheap = w(name="Cheap")
    band_only = w(name="Band")
    pricey = w(name="Pricey")
    unpriced = w(name="Unpriced")
    unrated = w(name="Unrated")
    cellar = [
        CellarItem(id=new_id(), wine_id=cheap.id, price_krw=15_000),
        CellarItem(id=new_id(), wine_id=cheap.id, price_krw=16_040),  # 평균 15,520 → 15,500원
        CellarItem(id=new_id(), wine_id=pricey.id, price_krw=60_000),
    ]
    tastings = [
        t(cheap, "2026-11-01T20:00:00+09:00", rating=4.0, price_band="30k_50k"),  # 셀러 가격이 우선
        t(cheap, "2026-11-02T20:00:00+09:00", rating=5.0),
        t(band_only, "2026-11-03T20:00:00+09:00", rating=4.5, price_band="10k_30k"),
        t(band_only, "2026-11-04T20:00:00+09:00", rating=4.5, price_band="10k_30k"),
        t(band_only, "2026-11-05T20:00:00+09:00", rating=4.5, price_band="30k_50k"),  # 많이 적은 가격대
        t(pricey, "2026-11-06T20:00:00+09:00", rating=4.0),
        t(unpriced, "2026-11-07T20:00:00+09:00", rating=4.5),
        t(unrated, "2026-11-07T21:00:00+09:00", price_band="under_10k"),  # 별점 없으면 빠짐
    ]
    stats = run(tastings, [cheap, band_only, pricey, unpriced, unrated], cellar=cellar)
    rows = [(v.wine.name, v.avg_rating, v.price_krw, v.price_band, v.price_source) for v in stats.value]
    assert rows == [
        ("Cheap", 4.5, 15_500, None, "cellar"),
        ("Band", 4.5, None, "10k_30k", "band"),  # 1~2만원대 (정렬은 약 2만원)
        ("Pricey", 4.0, 60_000, None, "cellar"),
        ("Unpriced", 4.5, None, None, None),  # 가격 없는 것은 맨 뒤
    ]


def test_api_stats(client):
    wid = new_id()
    client.put(f"/api/wines/{wid}", json={"name": "G7", "type": "red", "country": "Chile", "grapes": ["Merlot"]})
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json={"wine_id": wid, "rating": 4.0, "price_band": "under_10k",
                                             "repurchase": "yes", "body": 3, "tasted_at": "2026-01-15T20:00:00+09:00"})
    client.put(f"/api/tastings/{new_id()}", json={"note": "와인 정보 없는 기록"})
    body = client.get("/api/stats", params={"period": "all", "tz_offset": 540}).json()
    assert body["period"] == "all" and body["since"] is None and body["generated_at"].endswith("Z")
    assert body["tastings"] == 1 and body["no_wine"] == 1 and body["avg_rating"] == 4.0
    assert body["types"] == [{"key": "red", "label": "레드", "count": 1, "avg_rating": 4.0}]
    assert body["countries"][0]["label"] == "칠레"
    assert body["taste"]["body"] == 3.0 and body["taste"]["count"] == 1
    assert len(body["months"]) == 12 and len(body["price_bands"]) == 5
    assert body["value"] == [{
        "wine": {"id": wid, "name": "G7", "producer": None, "vintage": None, "type": "red"},
        "count": 1, "avg_rating": 4.0, "price_krw": None, "price_band": "under_10k", "price_source": "band",
    }]
    assert client.get("/api/stats", params={"period": "week"}).status_code == 422
    assert client.get("/api/stats", params={"tz_offset": 9999}).status_code == 422
    year = client.get("/api/stats", params={"period": "year"}).json()
    assert year["since"].endswith("-01-01")
