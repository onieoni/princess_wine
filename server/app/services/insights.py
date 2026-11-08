"""취향 분석 (3단계 M14): 기록을 AI에 보낼 짧은 글로 정리한다.

- 와인마다 한 줄: 와인 정보 | 기록 수와 별점 | 평균 맛 수치 | 자주 나온 향 | 재구매 의향 | 가격대(또는 셀러 병당 가격)
- **메모 원문·받아쓰기·총평·음식은 보내지 않는다** (개인적인 내용이 섞일 수 있어서). 와인 이름은 보낸다.
- 와인이 연결된 기록만 쓰고, 별점 있는 기록이 MIN_RATED개 이상일 때만 분석한다.
- 와인이 아주 많으면 최근에 마신 MAX_WINES가지만 보낸다 (비용을 일정하게).
"""

from collections import Counter
from dataclasses import dataclass

from sqlmodel import Session, select

from ..models import TASTE_LEVEL_FIELDS, CellarItem, Tasting, Wine
from ..timeutil import to_utc
from .search import TYPE_LABELS

MIN_RATED = 5
MAX_WINES = 120
MAX_AROMAS = 6

TASTE_LABELS = {"sweetness": "당도", "acidity": "산도", "tannin": "타닌", "body": "바디", "finish": "여운"}
REPURCHASE_LABELS = {"yes": "또 살래요", "maybe": "글쎄요", "no": "안 살래요"}
PRICE_BAND_LABELS = {
    "under_10k": "1만원 미만", "10k_30k": "1~2만원대", "30k_50k": "3~4만원대", "50k_100k": "5~9만원대", "over_100k": "10만원 이상",
}


def countable_pairs(session: Session) -> list[tuple[Tasting, Wine]]:
    """분석에 쓸 수 있는 기록 (와인이 연결된 것)."""
    wines = {w.id: w for w in session.exec(select(Wine)).all()}
    return [(t, wines[t.wine_id]) for t in session.exec(select(Tasting)).all() if t.wine_id in wines]


def rated_count(pairs: list[tuple[Tasting, Wine]]) -> int:
    return sum(1 for t, _ in pairs if t.rating is not None)


def _num(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _wine_info(wine: Wine) -> str:
    head = " ".join(p for p in [wine.producer if wine.producer != wine.name else None, wine.name] if p) or "이름 모름"
    head += f" {wine.vintage}" if wine.vintage else ""
    parts = [
        head,
        TYPE_LABELS.get(wine.type or "", ""),
        " ".join(p for p in [wine.country, wine.region] if p),
        ", ".join(wine.grapes or []),
    ]
    return " / ".join(p for p in parts if p)


def _wine_line(wine: Wine, tastings: list[Tasting], cellar_price: float | None) -> str:
    ratings = [t.rating for t in tastings if t.rating is not None]
    if ratings:
        avg = sum(ratings) / len(ratings)
        rating = f"{len(tastings)}번, 별점 {'/'.join(_num(r) for r in ratings)}" + (f" (평균 {_num(avg)})" if len(ratings) > 1 else "")
    else:
        rating = f"{len(tastings)}번, 별점 없음"
    taste = []
    for field in TASTE_LEVEL_FIELDS:
        values = [getattr(t, field) for t in tastings if getattr(t, field) is not None]
        if values:
            taste.append(f"{TASTE_LABELS[field]} {_num(sum(values) / len(values))}")
    aromas = Counter(a for t in tastings for a in (t.aromas or []))
    repurchase = Counter(t.repurchase for t in tastings if t.repurchase)
    bands = Counter(t.price_band for t in tastings if t.price_band)
    if cellar_price is not None:
        price = f"병당 {round(cellar_price / 100) * 100:,}원"
    elif bands:
        price = ", ".join(PRICE_BAND_LABELS.get(b, b) for b, _ in bands.most_common())
    else:
        price = "가격 모름"
    parts = [
        _wine_info(wine),
        rating,
        " ".join(taste) or "맛 수치 없음",
        "향: " + (", ".join(a for a, _ in aromas.most_common(MAX_AROMAS)) or "없음"),
        "재구매: " + (", ".join(f"{REPURCHASE_LABELS.get(k, k)} {n}" for k, n in repurchase.most_common()) or "답 없음"),
        price,
    ]
    return "- " + " | ".join(parts)


@dataclass
class Records:
    text: str
    tastings: int  # 보낸 기록 수
    wines: int


def build_records(pairs: list[tuple[Tasting, Wine]], cellar: list[CellarItem]) -> Records:
    by_wine: dict[str, list[Tasting]] = {}
    wines: dict[str, Wine] = {}
    for t, w in pairs:
        by_wine.setdefault(w.id, []).append(t)
        wines[w.id] = w
    for ts in by_wine.values():
        ts.sort(key=lambda t: to_utc(t.tasted_at))  # 별점은 마신 순서대로
    # 최근에 마신 와인부터 MAX_WINES가지
    order = sorted(by_wine, key=lambda wid: to_utc(by_wine[wid][-1].tasted_at), reverse=True)[:MAX_WINES]

    prices: dict[str, list[int]] = {}
    for item in cellar:
        if item.wine_id and item.price_krw is not None:
            prices.setdefault(item.wine_id, []).append(item.price_krw)

    used = [t for wid in order for t in by_wine[wid]]
    first = min(to_utc(t.tasted_at) for t in used)
    last = max(to_utc(t.tasted_at) for t in used)
    header = f"내 와인 기록: {len(used)}번, 와인 {len(order)}가지 ({first:%Y-%m-%d} ~ {last:%Y-%m-%d})"
    lines = [
        _wine_line(wines[wid], by_wine[wid], sum(prices[wid]) / len(prices[wid]) if wid in prices else None)
        for wid in order
    ]
    return Records(text="\n".join([header, "", *lines]), tastings=len(used), wines=len(order))
