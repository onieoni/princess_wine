"""기록 검색 (M9).

기록이 수천 개 수준이라 DB 전문 검색 대신 파이썬에서 거른다. 그래야 아래 규칙을 쉽게 지킬 수 있다.
- 띄어쓰기·대소문자·악센트·기호 무시 ('피노 누아' = '피노누아', 'Château' = 'chateau')
- 한국어 두 글자 단어도 찾음 ('체리', '오크') — 부분 문자열 비교
- 자주 쓰는 표기 차이를 묶음 ('까베르네' = '카베르네', 'Cabernet' = '카베르네', 'France' = '프랑스')
- 검색어의 낱말이 모두 들어 있어야 함 (어느 칸에 있든)

폰(web/src/lib/search.ts)도 오프라인에서 같은 규칙으로 찾는다. 표기 묶음표는 /api/facets로 내려보낸다.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from ..models import Tasting, Wine
from ..timeutil import to_utc
from .matching import compact

# (바꿀 표기, 기준 표기). 띄어쓰기를 없앤 소문자 글자에 적용한다. 긴 것부터 바꾼다.
ALIASES: list[tuple[str, str]] = [
    # 품종 — 한국어 표기 차이
    ("까베르네", "카베르네"), ("까쇼", "카베르네소비뇽"), ("쇼비뇽", "소비뇽"), ("쏘비뇽", "소비뇽"),
    ("샤르도네이", "샤르도네"), ("샤도네이", "샤르도네"), ("샤도네", "샤르도네"),
    ("메를롯", "메를로"), ("멀롯", "메를로"), ("쉬라즈", "시라즈"), ("쉬라", "시라"),
    ("피노누아르", "피노누아"), ("삐노", "피노"), ("리즐링", "리슬링"), ("진판들", "진판델"),
    ("산조베제", "산지오베제"), ("뗌쁘라니요", "템프라니요"), ("그르나쉬", "그르나슈"), ("가르나차", "그르나슈"),
    # 품종 — 영어 → 한국어
    ("cabernet", "카베르네"), ("sauvignon", "소비뇽"), ("merlot", "메를로"), ("pinot", "피노"),
    ("noir", "누아"), ("chardonnay", "샤르도네"), ("shiraz", "시라즈"), ("syrah", "시라"),
    ("riesling", "리슬링"), ("malbec", "말벡"), ("zinfandel", "진판델"), ("sangiovese", "산지오베제"),
    ("tempranillo", "템프라니요"), ("nebbiolo", "네비올로"), ("grenache", "그르나슈"), ("garnacha", "그르나슈"),
    ("carmenere", "카르메네르"), ("blanc", "블랑"), ("moscato", "모스카토"), ("muscat", "뮈스카"),
    # 국가
    ("이태리", "이탈리아"), ("france", "프랑스"), ("chile", "칠레"), ("italy", "이탈리아"), ("italia", "이탈리아"),
    ("spain", "스페인"), ("espana", "스페인"), ("unitedstates", "미국"), ("usa", "미국"), ("australia", "호주"),
    ("argentina", "아르헨티나"), ("germany", "독일"), ("newzealand", "뉴질랜드"), ("portugal", "포르투갈"),
    ("southafrica", "남아프리카공화국"), ("남아공", "남아프리카공화국"),
]
_ALIASES_SORTED = sorted(ALIASES, key=lambda pair: len(pair[0]), reverse=True)

TYPE_LABELS = {
    "red": "레드", "white": "화이트", "rose": "로제", "sparkling": "스파클링",
    "dessert": "디저트", "fortified": "주정강화",
}


def canon(text: str | None) -> str:
    """비교용 기준 글자: 띄어쓰기 등을 없애고 표기 차이를 묶는다."""
    value = compact(text)
    for old, new in _ALIASES_SORTED:
        value = value.replace(old, new)
    return value


def haystack(tasting: Tasting, wine: Wine | None) -> str:
    """기록 하나에서 찾을 글 (칸 사이는 '|'로 나눠 칸을 넘는 우연한 일치를 막는다).
    원래 글자와 표기를 묶은 글자를 둘 다 넣어 'cab'처럼 영어 일부로도 찾을 수 있게 한다."""
    parts: list[str | None] = [tasting.note, tasting.summary, tasting.food_pairing, tasting.transcript, *(tasting.aromas or [])]
    if wine is not None:
        parts += [wine.name, wine.producer, wine.country, wine.region, TYPE_LABELS.get(wine.type or ""), *(wine.grapes or [])]
    out: list[str] = []
    for part in parts:
        if part:
            out += [compact(part), canon(part)]
    return "|".join(out)


def query_words(query: str | None) -> list[str]:
    return [w for w in (query or "").split() if compact(w)]


def matches(hay: str, words: list[str]) -> bool:
    return all(compact(w) in hay or canon(w) in hay for w in words)


@dataclass
class Filters:
    q: str | None = None
    types: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)  # canon(국가)
    grapes: list[str] = field(default_factory=list)  # canon(품종)
    rating_min: float | None = None
    repurchase: list[str] = field(default_factory=list)
    price_bands: list[str] = field(default_factory=list)
    date_from: datetime | None = None
    date_to: datetime | None = None


def keep(tasting: Tasting, wine: Wine | None, f: Filters) -> bool:
    if f.types and (wine is None or wine.type not in f.types):
        return False
    if f.countries and (wine is None or canon(wine.country) not in f.countries):
        return False
    if f.grapes and (wine is None or not {canon(g) for g in wine.grapes or []} & set(f.grapes)):
        return False
    if f.rating_min is not None and (tasting.rating is None or tasting.rating < f.rating_min):
        return False
    if f.repurchase and tasting.repurchase not in f.repurchase:
        return False
    if f.price_bands and tasting.price_band not in f.price_bands:
        return False
    when = to_utc(tasting.tasted_at)
    if f.date_from is not None and when < to_utc(f.date_from):
        return False
    if f.date_to is not None and when >= to_utc(f.date_to):
        return False
    words = query_words(f.q)
    return not words or matches(haystack(tasting, wine), words)


def sort_key_latest(t: Tasting) -> tuple:
    return (to_utc(t.tasted_at), t.id)


def sort_key_rating(t: Tasting) -> tuple:
    # 별점 높은 순, 별점 없는 것은 맨 뒤, 같으면 최신순
    return (t.rating is not None, t.rating or 0, to_utc(t.tasted_at), t.id)


def search(pairs: list[tuple[Tasting, Wine | None]], f: Filters, sort: str = "latest") -> list[Tasting]:
    found = [t for t, w in pairs if keep(t, w, f)]
    found.sort(key=sort_key_rating if sort == "rating" else sort_key_latest, reverse=True)
    return found


@dataclass
class Facet:
    key: str
    label: str
    count: int


def _has_hangul(text: str) -> bool:
    return any("가" <= ch <= "힣" for ch in text)


def pick_label(key: str, names: Counter[str], korean_key_label: bool = False) -> str:
    """같은 값의 여러 표기 중 보여 줄 이름: 한국어 표기를 먼저, 없으면 가장 많이 쓴 표기.
    korean_key_label: 한국어 표기가 없어도 기준 글자가 한국어면 그것을 이름으로 쓴다 (국가: France → 프랑스)."""
    hangul = [n for n, _ in names.most_common() if _has_hangul(n)]
    if hangul:
        return hangul[0]
    if korean_key_label and _has_hangul(key):
        return key
    return names.most_common(1)[0][0]


def _group(values: list[str], korean_key_label: bool = False) -> list[Facet]:
    """표기가 달라도 같은 값은 묶는다(France = 프랑스)."""
    groups: dict[str, Counter[str]] = {}
    for value in values:
        key = canon(value)
        if key:
            groups.setdefault(key, Counter())[value.strip()] += 1
    facets = []
    for key, names in groups.items():
        label = pick_label(key, names, korean_key_label)
        facets.append(Facet(key=key, label=label, count=sum(names.values())))
    facets.sort(key=lambda f: (-f.count, f.label))
    return facets


def facets(pairs: list[tuple[Tasting, Wine | None]]) -> dict[str, list[Facet]]:
    """필터에 보여 줄 값과 기록 수 (실제로 있는 값만)."""
    types = Counter(w.type for _, w in pairs if w is not None and w.type)
    return {
        "types": [Facet(key=k, label=TYPE_LABELS.get(k, k), count=n) for k, n in types.most_common()],
        "countries": _group([w.country for _, w in pairs if w is not None and w.country], korean_key_label=True),
        "grapes": _group([g for _, w in pairs if w is not None for g in (w.grapes or [])]),
    }
