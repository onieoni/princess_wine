"""기록 검색·필터 (M9). 규칙은 services/search.py."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime
from sqlmodel import Session, select

from ..models import Tasting, Wine
from ..schemas import FacetOut, FacetsOut, SearchPage
from ..services.search import ALIASES, Filters, canon, facets, search
from .deps import SessionDep
from .serialize import tasting_summary

router = APIRouter(prefix="/api", tags=["search"])

ListParam = Annotated[list[str], Query()]


def _pairs(session: Session) -> list[tuple[Tasting, Wine | None]]:
    wines = {w.id: w for w in session.exec(select(Wine)).all()}
    return [(t, wines.get(t.wine_id or "")) for t in session.exec(select(Tasting)).all()]


@router.get("/search", response_model=SearchPage)
def search_tastings(
    session: SessionDep,
    q: str | None = None,
    types: Annotated[list[str], Query(alias="type")] = [],  # noqa: B006 (FastAPI 쿼리 기본값)
    country: ListParam = [],  # noqa: B006
    grape: ListParam = [],  # noqa: B006
    rating_min: Annotated[float | None, Query(ge=0.5, le=5)] = None,
    repurchase: ListParam = [],  # noqa: B006
    price_band: ListParam = [],  # noqa: B006
    date_from: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    date_to: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    sort: Literal["latest", "rating"] = "latest",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SearchPage:
    """검색어(낱말 모두 포함) + 필터(같은 항목 안에서는 하나라도, 항목끼리는 모두). 작성 중 기록도 포함."""
    filters = Filters(
        q=q, types=types, countries=[canon(c) for c in country], grapes=[canon(g) for g in grape],
        rating_min=rating_min, repurchase=repurchase, price_bands=price_band, date_from=date_from, date_to=date_to,
    )
    found = search(_pairs(session), filters, sort)
    page = found[offset : offset + limit]
    end = offset + len(page)
    return SearchPage(
        items=[tasting_summary(session, t) for t in page],
        total=len(found),
        next_offset=end if end < len(found) else None,
    )


@router.get("/facets", response_model=FacetsOut)
def get_facets(session: SessionDep) -> FacetsOut:
    """필터에 보여 줄 값(실제로 있는 것만, 기록 수)과 표기 묶음표 (폰의 오프라인 검색용)."""
    found = facets(_pairs(session))
    to_out = lambda items: [FacetOut(key=f.key, label=f.label, count=f.count) for f in items]  # noqa: E731
    return FacetsOut(
        types=to_out(found["types"]), countries=to_out(found["countries"]), grapes=to_out(found["grapes"]),
        aliases=[list(pair) for pair in ALIASES],
    )
