import base64
import binascii
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from ..models import Tasting, Wine
from ..schemas import TastingDetail, TastingIn, TastingPage
from ..services.jobs import enqueue
from ..services.pipeline import AI_TASTING_FIELDS, clean_tags, structuring_text
from ..timeutil import to_utc, utc_now
from .deps import SessionDep, SettingsDep, wake_worker
from .serialize import tasting_detail, tasting_summary

router = APIRouter(prefix="/api/tastings", tags=["tastings"])

# 사용자가 직접 바꾸면 기록해 두고, 이후 AI 정리가 덮어쓰지 않게 하는 항목
USER_TRACKED_FIELDS = {*AI_TASTING_FIELDS, "rating", "repurchase"}
NOT_NULLABLE_FIELDS = ("status", "tasted_at", "aromas")


def ensure_tasting(session: Session, tasting_id: str) -> Tasting:
    """사진·녹음이 기록보다 먼저 올라와도 되도록, 없으면 '작성 중' 기록을 만든다."""
    tasting = session.get(Tasting, tasting_id)
    if tasting is None:
        tasting = Tasting(id=tasting_id)
        session.add(tasting)
        session.flush()
    return tasting


def _encode_cursor(tasting: Tasting) -> str:
    raw = f"{to_utc(tasting.tasted_at).isoformat()}|{tasting.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        when, tasting_id = base64.urlsafe_b64decode(padded).decode().split("|", 1)
        return to_utc(datetime.fromisoformat(when)), tasting_id
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise HTTPException(400, "잘못된 cursor 값입니다") from exc


@router.get("", response_model=TastingPage)
def list_tastings(
    session: SessionDep,
    status: Literal["draft", "complete"] | None = None,
    cursor: str | None = None,
    limit: int = Query(20, ge=1, le=100),
) -> TastingPage:
    query = select(Tasting)
    if status:
        query = query.where(Tasting.status == status)
    if cursor:
        when, last_id = _decode_cursor(cursor)
        query = query.where(or_(Tasting.tasted_at < when, and_(Tasting.tasted_at == when, col(Tasting.id) < last_id)))
    rows = session.exec(query.order_by(col(Tasting.tasted_at).desc(), col(Tasting.id).desc()).limit(limit + 1)).all()
    items = rows[:limit]
    return TastingPage(
        items=[tasting_summary(session, t) for t in items],
        next_cursor=_encode_cursor(items[-1]) if len(rows) > limit else None,
    )


@router.get("/{tasting_id}", response_model=TastingDetail)
def get_tasting(tasting_id: UUID, session: SessionDep) -> TastingDetail:
    tasting = session.get(Tasting, str(tasting_id))
    if tasting is None:
        raise HTTPException(404, "없는 기록입니다")
    return tasting_detail(session, tasting)


@router.put("/{tasting_id}", response_model=TastingDetail)
def upsert_tasting(
    tasting_id: UUID,
    body: TastingIn,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    response: Response,
) -> TastingDetail:
    """보낸 항목만 바꾼다. 같은 요청을 여러 번 보내도 결과가 같다 (오프라인 재전송 대비).
    직접 쓴 맛 메모(note)가 바뀌면 AI 정리 작업을 건다."""
    fields = body.model_fields_set
    for name in NOT_NULLABLE_FIELDS:
        if name in fields and getattr(body, name) is None:
            raise HTTPException(422, f"{name}은(는) 비울 수 없습니다")
    if "wine_id" in fields and body.wine_id is not None and session.get(Wine, body.wine_id) is None:
        raise HTTPException(404, "없는 와인입니다")

    tid = str(tasting_id)
    tasting = session.get(Tasting, tid)
    created = tasting is None
    if tasting is None:
        tasting = Tasting(id=tid)
        session.add(tasting)

    old_note = tasting.note
    edited = list(tasting.user_edited or [])
    for name in sorted(fields):
        value = getattr(body, name)
        if name == "tasted_at":
            value = to_utc(value)
        elif name == "aromas":
            value = clean_tags(value)
        setattr(tasting, name, value)
        if name in USER_TRACKED_FIELDS and name not in edited:
            edited.append(name)
    tasting.user_edited = edited

    if tasting.status == "complete" and tasting.rating is None:
        raise HTTPException(422, "완료하려면 별점이 필요합니다")

    tasting.updated_at = utc_now()
    note_changed = "note" in fields and tasting.note != old_note
    if note_changed and structuring_text(tasting):
        session.flush()
        enqueue(session, "structure", tid, max_attempts=settings.job_max_attempts)
    session.commit()
    session.refresh(tasting)
    if note_changed:
        wake_worker(request)
    response.status_code = 201 if created else 200
    return tasting_detail(session, tasting)
