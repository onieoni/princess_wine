"""셀러(가지고 있는 와인) API (M11). ID는 폰이 만든 UUID이고, 같은 요청을 다시 보내도 결과가 같다."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from sqlmodel import Session, col, select

from ..models import CellarItem, Job, Photo, Tasting, Wine
from ..schemas import CellarDetail, CellarIn, CellarItemOut
from ..services.wines import cleanup_label_wine
from ..timeutil import utc_now
from .deps import SessionDep, SettingsDep
from .serialize import cellar_detail, cellar_item_out

router = APIRouter(prefix="/api/cellar", tags=["cellar"])


def ensure_cellar_item(session: Session, item_id: str) -> CellarItem:
    """병 사진이 셀러 항목보다 먼저 올라와도 되도록, 없으면 만든다 (사진으로 넣은 항목)."""
    item = session.get(CellarItem, item_id)
    if item is None:
        item = CellarItem(id=item_id, source="photo")
        session.add(item)
        session.flush()
    return item


def _get(session: Session, item_id: UUID) -> CellarItem:
    item = session.get(CellarItem, str(item_id))
    if item is None:
        raise HTTPException(404, "셀러에 없는 항목입니다")
    return item


@router.get("", response_model=list[CellarItemOut])
def list_cellar(session: SessionDep) -> list[CellarItemOut]:
    """전체 셀러 (다 마신 것도 포함, 화면에서 '가진 와인'·'지난 와인'으로 나눈다). 최근에 산·넣은 순."""
    items = session.exec(select(CellarItem)).all()
    ordered = sorted(
        items,
        key=lambda i: (i.purchased_on.isoformat() if i.purchased_on else "", i.created_at.isoformat()),
        reverse=True,
    )
    return [cellar_item_out(session, i) for i in ordered]


@router.get("/{item_id}", response_model=CellarDetail)
def get_cellar_item(item_id: UUID, session: SessionDep) -> CellarDetail:
    return cellar_detail(session, _get(session, item_id))


@router.put("/{item_id}", response_model=CellarDetail)
def upsert_cellar_item(item_id: UUID, body: CellarIn, session: SessionDep, response: Response) -> CellarDetail:
    """보낸 항목만 바꾼다 (없으면 새로 만든다). 수량은 마지막 값이 이긴다 (1인 사용)."""
    fields = body.model_fields_set
    if "wine_id" in fields and body.wine_id is not None and session.get(Wine, body.wine_id) is None:
        raise HTTPException(404, "없는 와인입니다")
    if "quantity" in fields and body.quantity is None:
        raise HTTPException(422, "수량은 비울 수 없습니다")
    if "source" in fields and body.source is None:
        raise HTTPException(422, "source는 비울 수 없습니다")

    iid = str(item_id)
    item = session.get(CellarItem, iid)
    created = item is None
    if item is None:
        item = CellarItem(id=iid)
        session.add(item)
    old_wine_id = item.wine_id
    for name in fields:
        setattr(item, name, getattr(body, name))
    item.updated_at = utc_now()
    if "wine_id" in fields and item.wine_id != old_wine_id:
        cleanup_label_wine(session, old_wine_id)
    session.commit()
    session.refresh(item)
    response.status_code = 201 if created else 200
    return cellar_detail(session, item)


@router.delete("/{item_id}", status_code=204)
def delete_cellar_item(item_id: UUID, session: SessionDep, settings: SettingsDep) -> Response:
    """셀러 항목과 그 병 사진을 지운다. 이 항목에서 마신 기록은 남기고 연결만 끊는다."""
    item = _get(session, item_id)
    photos = session.exec(select(Photo).where(Photo.cellar_item_id == item.id)).all()
    photo_ids = [p.id for p in photos]
    for job in session.exec(select(Job).where(col(Job.target_id).in_(photo_ids or [""]))).all():
        session.delete(job)
    for tasting in session.exec(select(Tasting).where(Tasting.cellar_item_id == item.id)).all():
        tasting.cellar_item_id = None
    wine = session.get(Wine, item.wine_id) if item.wine_id else None
    if wine is not None and wine.cover_photo_id in photo_ids:
        # 같은 와인의 기록 라벨 사진이나 다른 셀러 항목의 병 사진을 대표 사진으로
        other = session.exec(
            select(Photo)
            .join(Tasting, col(Photo.tasting_id) == col(Tasting.id))
            .where(Tasting.wine_id == wine.id, Photo.kind == "label")
            .order_by(col(Photo.created_at))
        ).first() or session.exec(
            select(Photo)
            .join(CellarItem, col(Photo.cellar_item_id) == col(CellarItem.id))
            .where(CellarItem.wine_id == wine.id, CellarItem.id != item.id)
            .order_by(col(Photo.created_at))
        ).first()
        wine.cover_photo_id = other.id if other else None
    files = [settings.media_path / rel for p in photos for rel in (p.path, p.thumb_path)]
    for photo in photos:
        session.delete(photo)
    session.flush()
    wine_id = item.wine_id
    session.delete(item)
    cleanup_label_wine(session, wine_id)
    session.commit()
    for path in files:  # DB에서 지운 뒤 파일 정리 (실패해도 삭제는 유지)
        path.unlink(missing_ok=True)
    return Response(status_code=204)
