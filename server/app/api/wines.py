from uuid import UUID

from fastapi import APIRouter, HTTPException

from ..models import Wine
from ..schemas import WineOut, WinePatch
from ..services.matching import match_key
from ..timeutil import utc_now
from .deps import SessionDep
from .serialize import wine_out

router = APIRouter(prefix="/api/wines", tags=["wines"])


def _get_wine(session: SessionDep, wine_id: UUID) -> Wine:
    wine = session.get(Wine, str(wine_id))
    if wine is None:
        raise HTTPException(404, "없는 와인입니다")
    return wine


@router.get("/{wine_id}", response_model=WineOut)
def get_wine(wine_id: UUID, session: SessionDep) -> WineOut:
    return wine_out(session, _get_wine(session, wine_id))


@router.patch("/{wine_id}", response_model=WineOut)
def patch_wine(wine_id: UUID, body: WinePatch, session: SessionDep) -> WineOut:
    wine = _get_wine(session, wine_id)
    for name in body.model_fields_set:
        value = getattr(body, name)
        if name == "grapes":
            value = [g.strip() for g in (value or []) if g.strip()]
        setattr(wine, name, value)
    wine.match_key = match_key(wine.producer, wine.name, wine.vintage)
    wine.updated_at = utc_now()
    session.commit()
    session.refresh(wine)
    return wine_out(session, wine)
