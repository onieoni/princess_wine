"""와인별 기록 통계, 재시음 이력, 기록을 다른 와인으로 옮길 때 정리 (M8)."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func
from sqlmodel import Session, col, select

from ..models import CellarItem, Photo, Tasting, Wine
from ..timeutil import to_utc
from .matching import Related, find_related


@dataclass
class WineStats:
    count: int = 0
    avg_rating: float | None = None
    last_rating: float | None = None
    last_tasted_at: datetime | None = None


def stats_of(tastings: list[Tasting]) -> WineStats:
    if not tastings:
        return WineStats()
    ratings = [t.rating for t in tastings if t.rating is not None]
    latest = max(tastings, key=lambda t: to_utc(t.tasted_at))
    return WineStats(
        count=len(tastings),
        avg_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        last_rating=latest.rating,
        last_tasted_at=latest.tasted_at,
    )


def tastings_by_wine(session: Session, wine_ids: list[str] | None = None) -> dict[str, list[Tasting]]:
    """와인 ID별 기록 목록 (최신순). wine_ids가 없으면 전체."""
    query = select(Tasting).where(col(Tasting.wine_id).is_not(None))
    if wine_ids is not None:
        if not wine_ids:
            return {}
        query = query.where(col(Tasting.wine_id).in_(wine_ids))
    grouped: dict[str, list[Tasting]] = {}
    for t in session.exec(query.order_by(col(Tasting.tasted_at).desc(), col(Tasting.id).desc())).all():
        grouped.setdefault(t.wine_id or "", []).append(t)
    return grouped


def all_wines(session: Session) -> list[Wine]:
    return list(session.exec(select(Wine)).all())


def related_wines(session: Session, producer: str | None, name: str | None, vintage: int | None,
                  exclude_id: str | None = None) -> Related[Wine]:
    return find_related(all_wines(session), producer, name, vintage, exclude_id=exclude_id)


@dataclass
class History:
    """기록 화면의 '전에 마신 와인이에요' 정보."""

    others: list[Tasting]  # 같은 와인의 다른 기록 (최신순)
    previous: list[Tasting]  # 그중 이 기록보다 먼저 마신 것
    other_vintages: list[tuple[Wine, list[Tasting]]]  # 기록이 있는 다른 빈티지


def history_of(session: Session, tasting: Tasting) -> History | None:
    if not tasting.wine_id:
        return None
    wine = session.get(Wine, tasting.wine_id)
    if wine is None:
        return None
    others = [t for t in tastings_by_wine(session, [wine.id]).get(wine.id, []) if t.id != tasting.id]
    when = to_utc(tasting.tasted_at)
    previous = [t for t in others if to_utc(t.tasted_at) < when]
    related = related_wines(session, wine.producer, wine.name, wine.vintage, exclude_id=wine.id)
    by_wine = tastings_by_wine(session, [w.id for w in related.other_vintages])
    vintages = [(w, by_wine[w.id]) for w in related.other_vintages if by_wine.get(w.id)]
    return History(others=others, previous=previous, other_vintages=vintages)


def relink_cleanup(session: Session, tasting: Tasting, old_wine_id: str | None) -> None:
    """기록이 다른 와인으로 옮겨진 뒤 정리한다.
    - 새 와인에 대표 사진이 없으면 이 기록의 라벨 사진을 쓴다.
    - 옛 와인이 라벨 인식이 만든 것이고 남은 기록·셀러 항목이 없으면 지운다 (직접 입력한 와인은 남김)."""
    session.flush()
    new_wine = session.get(Wine, tasting.wine_id) if tasting.wine_id else None
    if new_wine is not None and new_wine.cover_photo_id is None:
        label = session.exec(
            select(Photo).where(Photo.tasting_id == tasting.id).order_by(col(Photo.kind) != "label", col(Photo.created_at))
        ).first()
        if label is not None:
            new_wine.cover_photo_id = label.id
    if old_wine_id and old_wine_id != tasting.wine_id:
        cleanup_label_wine(session, old_wine_id)


def cleanup_label_wine(session: Session, wine_id: str | None) -> None:
    """라벨 인식이 만든 와인에 기록도 셀러 항목도 남지 않았으면 지운다 (직접 입력한 와인은 남김)."""
    if not wine_id:
        return
    session.flush()
    wine = session.get(Wine, wine_id)
    if wine is None or wine.source != "label":
        return
    tastings = session.exec(select(func.count()).select_from(Tasting).where(Tasting.wine_id == wine_id)).one()
    cellar = session.exec(select(func.count()).select_from(CellarItem).where(CellarItem.wine_id == wine_id)).one()
    if tastings == 0 and cellar == 0:
        session.delete(wine)
