import base64
import binascii
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from ..models import CellarItem, Job, Photo, Tasting, VoiceMemo, Wine
from ..schemas import TastingDetail, TastingIn, TastingPage
from ..services.jobs import enqueue
from ..services.pipeline import AI_TASTING_FIELDS, clean_tags, structuring_text
from ..services.wines import relink_cleanup
from ..timeutil import to_utc, utc_now
from .deps import SessionDep, SettingsDep, wake_worker
from .serialize import related_ids, tasting_detail, tasting_summary

router = APIRouter(prefix="/api/tastings", tags=["tastings"])

# 사용자가 직접 바꾸면 기록해 두고, 이후 AI 정리가 덮어쓰지 않게 하는 항목
USER_TRACKED_FIELDS = {*AI_TASTING_FIELDS, "rating", "repurchase", "price_band"}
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
    if "cellar_item_id" in fields and body.cellar_item_id is not None and session.get(CellarItem, body.cellar_item_id) is None:
        raise HTTPException(404, "셀러에 없는 항목입니다")

    tid = str(tasting_id)
    tasting = session.get(Tasting, tid)
    created = tasting is None
    if tasting is None:
        tasting = Tasting(id=tid)
        session.add(tasting)

    old_note = tasting.note
    old_wine_id = tasting.wine_id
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
    if "wine_id" in fields and tasting.wine_id != old_wine_id:
        # 다른 와인으로 옮김 (후보에서 고름, 기존 와인 고르기): 대표 사진 넘기기, 빈 자동 생성 와인 정리
        relink_cleanup(session, tasting, old_wine_id)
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


def _get_tasting(session: Session, tasting_id: UUID) -> Tasting:
    tasting = session.get(Tasting, str(tasting_id))
    if tasting is None:
        raise HTTPException(404, "없는 기록입니다")
    return tasting


@router.post("/{tasting_id}/structure", response_model=TastingDetail)
def restructure(tasting_id: UUID, request: Request, session: SessionDep, settings: SettingsDep) -> TastingDetail:
    """맛 메모·받아쓰기로 AI 정리를 다시 한다 ('다시 정리' 버튼)."""
    tasting = _get_tasting(session, tasting_id)
    if not structuring_text(tasting):
        raise HTTPException(400, "정리할 맛 메모가 없습니다")
    enqueue(session, "structure", tasting.id, max_attempts=settings.job_max_attempts)
    session.commit()
    wake_worker(request)
    return tasting_detail(session, tasting)


@router.post("/{tasting_id}/retry", response_model=TastingDetail)
def retry_failed(tasting_id: UUID, request: Request, session: SessionDep, settings: SettingsDep) -> TastingDetail:
    """이 기록에서 실패한 작업(라벨 인식, 받아쓰기, 정리)을 다시 시도한다."""
    tasting = _get_tasting(session, tasting_id)
    failed = session.exec(
        select(Job).where(col(Job.target_id).in_(related_ids(session, tasting.id)), Job.status == "failed")
    ).all()
    for job in failed:
        enqueue(session, job.kind, job.target_id, max_attempts=settings.job_max_attempts)
    session.commit()
    if failed:
        wake_worker(request)
    return tasting_detail(session, tasting)


@router.delete("/{tasting_id}", status_code=204)
def delete_tasting(tasting_id: UUID, session: SessionDep, settings: SettingsDep) -> Response:
    """기록과 그 사진·녹음 파일을 지운다. 와인 정보는 다른 기록이나 셀러에서 쓸 수 있어 남긴다."""
    tasting = _get_tasting(session, tasting_id)
    photos = session.exec(select(Photo).where(Photo.tasting_id == tasting.id)).all()
    voices = session.exec(select(VoiceMemo).where(VoiceMemo.tasting_id == tasting.id)).all()
    photo_ids = {p.id for p in photos}
    targets = [tasting.id, *photo_ids, *(v.id for v in voices)]

    for job in session.exec(select(Job).where(col(Job.target_id).in_(targets))).all():
        session.delete(job)

    if tasting.wine_id:
        wine = session.get(Wine, tasting.wine_id)
        if wine is not None and wine.cover_photo_id in photo_ids:
            # 같은 와인의 다른 기록에 라벨 사진이 있으면 그걸 대표 사진으로
            other = session.exec(
                select(Photo)
                .join(Tasting, col(Photo.tasting_id) == col(Tasting.id))
                .where(Tasting.wine_id == wine.id, Photo.tasting_id != tasting.id, Photo.kind == "label")
                .order_by(col(Photo.created_at))
            ).first()
            wine.cover_photo_id = other.id if other else None

    files = [settings.media_path / rel for p in photos for rel in (p.path, p.thumb_path)]
    files += [settings.media_path / v.audio_path for v in voices]
    for row in (*photos, *voices):
        session.delete(row)
    session.flush()
    session.delete(tasting)
    session.commit()

    for path in files:  # DB에서 지운 뒤 파일 정리 (실패해도 기록 삭제는 유지)
        path.unlink(missing_ok=True)
    return Response(status_code=204)
