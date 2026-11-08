"""통계 (3단계 M13).

기록이 수천 개 수준이라 DB에서 모으지 않고 파이썬에서 센다 (검색과 같은 방식).
- 와인이 연결된 기록만 센다 (작성 중이어도 와인이 있으면 마신 것으로 본다). 와인이 없는 기록은 개수만 알려 준다.
- 날짜(월별·기간)는 폰의 시간대로 나눈다. 폰이 UTC와의 차이(분)를 보낸다.
- 가격: 기록의 가격대 → 셀러에서 '마시기'로 이어진 항목의 병당 가격 → 그 와인의 셀러 병당 가격(평균) 순으로 쓴다.
- 가성비 순위: 별점 있는 와인을 병당 가격이 낮은 순으로 모두 돌려주고, 폰이 기준 별점(3.5/4.0/4.5)으로 거른다.
  셀러 가격이 있으면 그 값(원), 없으면 기록에 적은 가격대를 쓴다 (정렬은 가격대의 대략 가운데 값으로).
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..models import PRICE_BANDS, TASTE_LEVEL_FIELDS, CellarItem, Tasting, Wine
from ..timeutil import to_utc
from .search import TYPE_LABELS, canon, pick_label

PERIODS = ("all", "year", "3m")
TOP_N = 5
CHART_MONTHS = 12  # '전체'일 때 월별 그래프는 최근 12개월
# 가성비 정렬에 쓰는 가격대의 대략 가운데 값(원). 화면에는 가격대 이름으로 보여 준다.
BAND_SORT_KRW = {"under_10k": 8_000, "10k_30k": 20_000, "30k_50k": 40_000, "50k_100k": 75_000, "over_100k": 150_000}


def price_band_of(krw: float | None) -> str | None:
    """병당 가격(원) → 가격대 (폰의 priceBandOf와 같은 규칙)."""
    if krw is None:
        return None
    if krw < 10_000:
        return "under_10k"
    if krw < 30_000:
        return "10k_30k"
    if krw < 50_000:
        return "30k_50k"
    if krw < 100_000:
        return "50k_100k"
    return "over_100k"


def _avg(values: Iterable[float]) -> float | None:
    items = list(values)
    return round(sum(items) / len(items), 2) if items else None


def _month_start(d: date, back: int = 0) -> date:
    """d가 속한 달의 1일에서 back개월 전."""
    index = d.year * 12 + (d.month - 1) - back
    return date(index // 12, index % 12 + 1, 1)


def period_start(period: str, today: date) -> date | None:
    if period == "year":
        return date(today.year, 1, 1)
    if period == "3m":
        return _month_start(today, back=2)  # 이번 달 포함 3개월
    return None


def chart_months(period: str, today: date) -> list[str]:
    """월별 그래프에 그릴 달 ('2026-11'), 오래된 것부터."""
    count = {"year": today.month, "3m": 3}.get(period, CHART_MONTHS)
    return [_month_start(today, back=i).strftime("%Y-%m") for i in range(count - 1, -1, -1)]


@dataclass
class Group:
    key: str
    label: str
    count: int
    avg_rating: float | None


@dataclass
class Month:
    month: str
    count: int
    avg_rating: float | None


@dataclass
class Band:
    band: str
    count: int
    avg_rating: float | None


@dataclass
class ValueWine:
    wine: Wine
    count: int  # 기간 안의 기록 수
    avg_rating: float
    price_krw: int | None  # 셀러 병당 가격 (평균)
    price_band: str | None  # 셀러 가격이 없을 때 기록에 적은 가격대
    sort_krw: int | None

    @property
    def price_source(self) -> str | None:
        return "cellar" if self.price_krw is not None else "band" if self.price_band else None


@dataclass
class Stats:
    period: str
    since: date | None
    tastings: int = 0
    no_wine: int = 0
    rated: int = 0
    avg_rating: float | None = None
    wines: int = 0
    repurchase_yes: int = 0
    repurchase_answered: int = 0
    months: list[Month] = field(default_factory=list)
    types: list[Group] = field(default_factory=list)
    countries: list[Group] = field(default_factory=list)
    grapes: list[Group] = field(default_factory=list)
    taste: dict[str, float | None] = field(default_factory=dict)
    taste_count: int = 0
    price_bands: list[Band] = field(default_factory=list)
    price_unknown: int = 0
    value: list[ValueWine] = field(default_factory=list)


def _top_groups(entries: list[tuple[str, Tasting]], korean_key_label: bool = False) -> list[Group]:
    """(표기, 기록) 목록을 표기를 묶어 세고, 많이 마신 순 상위 TOP_N개."""
    names: dict[str, Counter[str]] = {}
    ratings: dict[str, list[float]] = {}
    counts: Counter[str] = Counter()
    for raw, tasting in entries:
        key = canon(raw)
        if not key:
            continue
        names.setdefault(key, Counter())[raw.strip()] += 1
        counts[key] += 1
        if tasting.rating is not None:
            ratings.setdefault(key, []).append(tasting.rating)
    groups = [
        Group(key=key, label=pick_label(key, names[key], korean_key_label), count=n, avg_rating=_avg(ratings.get(key, [])))
        for key, n in counts.items()
    ]
    groups.sort(key=lambda g: (-g.count, -(g.avg_rating or 0), g.label))
    return groups[:TOP_N]


def _cellar_prices(cellar: list[CellarItem]) -> dict[str, float]:
    """와인별 셀러 병당 가격 평균."""
    prices: dict[str, list[int]] = {}
    for item in cellar:
        if item.wine_id and item.price_krw is not None:
            prices.setdefault(item.wine_id, []).append(item.price_krw)
    return {wid: sum(p) / len(p) for wid, p in prices.items()}


def compute(
    tastings: list[Tasting],
    wines: dict[str, Wine],
    cellar: list[CellarItem],
    period: str,
    now: datetime,
    tz_offset_min: int,
) -> Stats:
    offset = timedelta(minutes=tz_offset_min)
    local_day = lambda t: (to_utc(t.tasted_at) + offset).date()  # noqa: E731
    today = (to_utc(now) + offset).date()
    since = period_start(period, today)
    stats = Stats(period=period, since=since)

    in_period = [t for t in tastings if since is None or local_day(t) >= since]
    pairs = [(t, wines[t.wine_id]) for t in in_period if t.wine_id in wines]
    stats.no_wine = len(in_period) - len(pairs)
    stats.tastings = len(pairs)
    if not pairs:
        stats.months = [Month(month=m, count=0, avg_rating=None) for m in chart_months(period, today)]
        stats.taste = dict.fromkeys(TASTE_LEVEL_FIELDS)
        stats.price_bands = [Band(band=b, count=0, avg_rating=None) for b in PRICE_BANDS]
        return stats

    rated = [t.rating for t, _ in pairs if t.rating is not None]
    stats.rated = len(rated)
    stats.avg_rating = _avg(rated)
    stats.wines = len({w.id for _, w in pairs})
    answered = [t.repurchase for t, _ in pairs if t.repurchase]
    stats.repurchase_answered = len(answered)
    stats.repurchase_yes = answered.count("yes")

    # 월별 (그래프에 그리는 달만)
    by_month: dict[str, list[Tasting]] = {m: [] for m in chart_months(period, today)}
    for t, _ in pairs:
        key = local_day(t).strftime("%Y-%m")
        if key in by_month:
            by_month[key].append(t)
    stats.months = [
        Month(month=m, count=len(ts), avg_rating=_avg(t.rating for t in ts if t.rating is not None))
        for m, ts in by_month.items()
    ]

    # 많이 마신 종류·국가·품종
    stats.types = _top_groups([(TYPE_LABELS.get(w.type, w.type), t) for t, w in pairs if w.type])
    label_to_type = {label: key for key, label in TYPE_LABELS.items()}
    for g in stats.types:  # 종류는 검색 필터 값(red 등)을 key로 돌려준다
        g.key = label_to_type.get(g.label, g.key)
    stats.countries = _top_groups([(w.country, t) for t, w in pairs if w.country], korean_key_label=True)
    stats.grapes = _top_groups([(g, t) for t, w in pairs for g in (w.grapes or []) if g])

    # 평균 맛
    stats.taste = {f: _avg(getattr(t, f) for t, _ in pairs if getattr(t, f) is not None) for f in TASTE_LEVEL_FIELDS}
    stats.taste_count = sum(1 for t, _ in pairs if any(getattr(t, f) is not None for f in TASTE_LEVEL_FIELDS))

    # 가격대별 평균 별점
    cellar_by_id = {c.id: c for c in cellar}
    wine_price = _cellar_prices(cellar)

    def band_of(t: Tasting) -> str | None:
        if t.price_band:
            return t.price_band
        linked = cellar_by_id.get(t.cellar_item_id or "")
        if linked is not None and linked.price_krw is not None:
            return price_band_of(linked.price_krw)
        return price_band_of(wine_price.get(t.wine_id or ""))

    by_band: dict[str, list[Tasting]] = {b: [] for b in PRICE_BANDS}
    for t, _ in pairs:
        band = band_of(t)
        if band in by_band:
            by_band[band].append(t)
        else:
            stats.price_unknown += 1
    stats.price_bands = [
        Band(band=b, count=len(ts), avg_rating=_avg(t.rating for t in ts if t.rating is not None)) for b, ts in by_band.items()
    ]

    # 가성비: 와인별 평균 별점과 병당 가격
    by_wine: dict[str, list[Tasting]] = {}
    for t, w in pairs:
        by_wine.setdefault(w.id, []).append(t)
    value: list[ValueWine] = []
    for wid, ts in by_wine.items():
        avg = _avg(t.rating for t in ts if t.rating is not None)
        if avg is None:
            continue
        cellar_krw = wine_price.get(wid)
        band = None
        if cellar_krw is None:
            # 기록에 가장 많이 적은 가격대 (같으면 최근 것)
            bands = [t.price_band for t in sorted(ts, key=lambda t: to_utc(t.tasted_at), reverse=True) if t.price_band]
            band = Counter(bands).most_common(1)[0][0] if bands else None
        price_krw = round(cellar_krw / 100) * 100 if cellar_krw is not None else None
        sort_krw = price_krw if price_krw is not None else BAND_SORT_KRW.get(band or "")
        value.append(ValueWine(wine=wines[wid], count=len(ts), avg_rating=avg, price_krw=price_krw, price_band=band, sort_krw=sort_krw))
    value.sort(key=lambda v: (v.sort_krw is None, v.sort_krw or 0, -v.avg_rating, -v.count, v.wine.name or ""))
    stats.value = value
    return stats
