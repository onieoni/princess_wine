"""같은 와인 찾기: 생산자·이름·빈티지를 정규화해서 비교한다."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Generic, Protocol, TypeVar


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    # 악센트 제거(Château → chateau). 한글은 다시 합쳐서 그대로 둔다.
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    text = unicodedata.normalize("NFKC", stripped).casefold()
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


def match_key(producer: str | None, name: str | None, vintage: int | None) -> str | None:
    """이름이 없으면 비교할 수 없으므로 None."""
    normalized_name = normalize_text(name)
    if not normalized_name:
        return None
    return f"{normalize_text(producer)}|{normalized_name}|{vintage if vintage is not None else 'nv'}"


# --- 비슷한 와인 찾기 (M8): 자동으로 합치지 않고 후보로만 보여 준다 ---
SIMILAR_NAME = 0.6  # 생산자가 같을 때 이름 유사도 기준
SIMILAR_FULL = 0.85  # 생산자+이름 전체 유사도 기준 (생산자를 못 읽었거나 이름에 섞였을 때)
MAX_SIMILAR = 5


def compact(value: str | None) -> str:
    """정규화하고 띄어쓰기까지 없앤 값 ('G 7' = 'g7', 'Château  Margaux' = 'chateaumargaux')."""
    return normalize_text(value).replace(" ", "")


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def _contains(a: str, b: str) -> bool:
    """한쪽 이름이 다른 쪽에 들어 있음 ('몬테스알파' ⊂ '몬테스알파카베르네소비뇽')."""
    if not a or not b:
        return False
    short, long = sorted((a, b), key=len)
    return len(short) >= 2 and short in long


class _HasIdentity(Protocol):
    id: str
    name: str | None
    producer: str | None
    vintage: int | None


W = TypeVar("W", bound=_HasIdentity)


@dataclass
class Related(Generic[W]):
    """라벨에서 읽은(또는 기록의) 와인과 관련된 내 와인들."""

    exact: W | None = None  # 생산자·이름·빈티지가 같음 (띄어쓰기·대소문자·악센트 무시)
    other_vintages: list[W] = field(default_factory=list)  # 생산자·이름은 같고 빈티지만 다름
    similar: list[tuple[W, float]] = field(default_factory=list)  # 비슷한 와인 (유사도 높은 순)


def find_related(wines: Iterable[W], producer: str | None, name: str | None, vintage: int | None,
                 exclude_id: str | None = None) -> Related[W]:
    result: Related[W] = Related()
    name_c, prod_c = compact(name), compact(producer)
    if not name_c:
        return result
    full_c = prod_c + name_c
    for wine in wines:
        if wine.id == exclude_id:
            continue
        w_name, w_prod = compact(wine.name), compact(wine.producer)
        if not w_name:
            continue
        if w_name == name_c and w_prod == prod_c:
            if wine.vintage == vintage and result.exact is None:
                result.exact = wine
            elif wine.vintage != vintage:
                result.other_vintages.append(wine)
            continue
        name_sim = _ratio(name_c, w_name)
        same_producer = bool(prod_c and w_prod) and (
            prod_c == w_prod or _ratio(prod_c, w_prod) >= SIMILAR_FULL or _contains(prod_c, w_prod)
        )
        producer_unknown = not prod_c or not w_prod
        full_sim = _ratio(full_c, w_prod + w_name)
        score = 0.0
        if same_producer and (name_sim >= SIMILAR_NAME or _contains(name_c, w_name)):
            score = max(name_sim, 0.75)
        elif producer_unknown and (name_sim >= SIMILAR_FULL or (_contains(name_c, w_name) and min(len(name_c), len(w_name)) >= 4)):
            score = max(name_sim, 0.7)
        if full_sim >= SIMILAR_FULL:
            score = max(score, full_sim)
        if score > 0:
            result.similar.append((wine, round(score, 3)))
    result.similar.sort(key=lambda pair: pair[1], reverse=True)
    del result.similar[MAX_SIMILAR:]
    result.other_vintages.sort(key=lambda w: (w.vintage is None, -(w.vintage or 0)))
    return result
