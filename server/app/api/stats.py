"""통계 (3단계 M13). 계산 규칙은 services/stats.py."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from sqlmodel import select

from ..models import CellarItem, Tasting, Wine
from ..schemas import StatBand, StatGroup, StatMonth, StatsOut, TasteAvg, ValueWineOut
from ..services.stats import compute
from ..timeutil import utc_now
from .deps import SessionDep
from .serialize import wine_brief

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", response_model=StatsOut)
def get_stats(
    session: SessionDep,
    period: Literal["all", "year", "3m"] = "all",
    # 폰의 시간대: UTC보다 몇 분 빠른지 (한국 540). 월별·기간을 폰의 날짜로 나눈다.
    tz_offset: Annotated[int, Query(ge=-720, le=840)] = 540,
) -> StatsOut:
    now = utc_now()
    wines = {w.id: w for w in session.exec(select(Wine)).all()}
    stats = compute(
        tastings=list(session.exec(select(Tasting)).all()),
        wines=wines,
        cellar=list(session.exec(select(CellarItem)).all()),
        period=period,
        now=now,
        tz_offset_min=tz_offset,
    )
    group = lambda items: [StatGroup(key=g.key, label=g.label, count=g.count, avg_rating=g.avg_rating) for g in items]  # noqa: E731
    return StatsOut(
        period=period,
        since=stats.since,
        generated_at=now,
        tastings=stats.tastings,
        no_wine=stats.no_wine,
        rated=stats.rated,
        avg_rating=stats.avg_rating,
        wines=stats.wines,
        repurchase_yes=stats.repurchase_yes,
        repurchase_answered=stats.repurchase_answered,
        months=[StatMonth(month=m.month, count=m.count, avg_rating=m.avg_rating) for m in stats.months],
        types=group(stats.types),
        countries=group(stats.countries),
        grapes=group(stats.grapes),
        taste=TasteAvg(**stats.taste, count=stats.taste_count),
        price_bands=[StatBand(band=b.band, count=b.count, avg_rating=b.avg_rating) for b in stats.price_bands],  # type: ignore[arg-type]
        price_unknown=stats.price_unknown,
        value=[
            ValueWineOut(
                wine=wine_brief(v.wine), count=v.count, avg_rating=v.avg_rating,  # type: ignore[arg-type]
                price_krw=v.price_krw, price_band=v.price_band, price_source=v.price_source,  # type: ignore[arg-type]
            )
            for v in stats.value
        ],
    )
