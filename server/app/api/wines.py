from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from sqlmodel import Session, select

from ..models import Wine
from ..schemas import WineCandidate, WineListItem, WineOut, WinePatch
from ..services.matching import match_key
from ..services.wines import all_wines, related_wines, tastings_by_wine
from ..timeutil import to_utc, utc_now
from .deps import SessionDep
from .serialize import wine_list_item, wine_out

router = APIRouter(prefix="/api/wines", tags=["wines"])


def _get_wine(session: Session, wine_id: UUID) -> Wine:
    wine = session.get(Wine, str(wine_id))
    if wine is None:
        raise HTTPException(404, "없는 와인입니다")
    return wine


def _apply(wine: Wine, body: WinePatch) -> None:
    for name in body.model_fields_set:
        value = getattr(body, name)
        if name == "grapes":
            value = [g.strip() for g in (value or []) if g.strip()]
        setattr(wine, name, value)
    wine.match_key = match_key(wine.producer, wine.name, wine.vintage)
    wine.updated_at = utc_now()


@router.get("", response_model=list[WineListItem])
def list_wines(session: SessionDep) -> list[WineListItem]:
    """내 와인 전체와 와인별 기록 통계. 최근에 마신 순 (기존 와인 고르기, 오프라인 찾아보기용)."""
    by_wine = tastings_by_wine(session)
    items = [wine_list_item(session, w, by_wine.get(w.id, [])) for w in all_wines(session)]
    items.sort(key=lambda i: (i.last_tasted_at is None, -(to_utc(i.last_tasted_at).timestamp() if i.last_tasted_at else 0),
                              (i.name or "").casefold()))
    return items


@router.get("/{wine_id}", response_model=WineOut)
def get_wine(wine_id: UUID, session: SessionDep) -> WineOut:
    return wine_out(session, _get_wine(session, wine_id))


@router.get("/{wine_id}/similar", response_model=list[WineCandidate])
def similar_wines(wine_id: UUID, session: SessionDep) -> list[WineCandidate]:
    """비슷한 와인 후보 ('혹시 이 와인인가요?'). 자동으로 합치지 않고 보여 주기만 한다."""
    wine = _get_wine(session, wine_id)
    related = related_wines(session, wine.producer, wine.name, wine.vintage, exclude_id=wine.id)
    pairs: list[tuple[Wine, str, float]] = []
    if related.exact is not None:  # 띄어쓰기 등만 다른 사실상 같은 와인
        pairs.append((related.exact, "same", 1.0))
    pairs += [(w, "similar", score) for w, score in related.similar]
    pairs += [(w, "other_vintage", 1.0) for w in related.other_vintages]
    by_wine = tastings_by_wine(session, [w.id for w, _, _ in pairs])
    return [
        WineCandidate(wine=wine_list_item(session, w, by_wine.get(w.id, [])), reason=reason, score=score)  # type: ignore[arg-type]
        for w, reason, score in pairs
    ]


@router.put("/{wine_id}", response_model=WineOut, status_code=201)
def put_wine(wine_id: UUID, body: WinePatch, session: SessionDep, response: Response) -> WineOut:
    """와인 직접 입력 (라벨을 못 읽었거나 사진이 없을 때).
    이미 있는 ID면 고치고, 생산자·이름·빈티지가 같은 와인이 이미 있으면 그 와인을 돌려준다
    (이때 돌려준 id가 요청한 id와 다를 수 있으니, 폰은 응답의 id를 써야 한다)."""
    wine = session.get(Wine, str(wine_id))
    if wine is not None:
        _apply(wine, body)
        session.commit()
        session.refresh(wine)
        response.status_code = 200
        return wine_out(session, wine)

    if not body.name:
        raise HTTPException(422, "와인 이름이 필요합니다")
    key = match_key(body.producer, body.name, body.vintage)
    existing = session.exec(select(Wine).where(Wine.match_key == key)).first() if key else None
    if existing is not None:
        response.status_code = 200
        return wine_out(session, existing)

    wine = Wine(id=str(wine_id))
    _apply(wine, body)
    session.add(wine)
    session.commit()
    session.refresh(wine)
    return wine_out(session, wine)


@router.patch("/{wine_id}", response_model=WineOut)
def patch_wine(wine_id: UUID, body: WinePatch, session: SessionDep) -> WineOut:
    wine = _get_wine(session, wine_id)
    _apply(wine, body)
    session.commit()
    session.refresh(wine)
    return wine_out(session, wine)
