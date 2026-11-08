"""DB 객체 → API 응답 변환."""

from sqlalchemy import func
from sqlmodel import Session, col, select

from ..models import Job, Photo, Tasting, VoiceMemo, Wine
from ..schemas import (
    JobOut,
    LastTasting,
    LookupMatch,
    LookupTasting,
    PhotoOut,
    TastingDetail,
    TastingSummary,
    VoiceOut,
    WineBrief,
    WineHistory,
    WineListItem,
    WineOut,
    WineTasting,
)
from ..services.jobs import ACTIVE_STATUSES
from ..services.storage import media_url
from ..services.wines import history_of, stats_of


def photo_out(photo: Photo) -> PhotoOut:
    return PhotoOut(
        id=photo.id, tasting_id=photo.tasting_id, kind=photo.kind,
        url=media_url(photo.path) or "", thumb_url=media_url(photo.thumb_path) or "",
        width=photo.width, height=photo.height, bytes=photo.bytes, created_at=photo.created_at,
    )


def voice_out(voice: VoiceMemo) -> VoiceOut:
    return VoiceOut(
        id=voice.id, tasting_id=voice.tasting_id, url=media_url(voice.audio_path) or "",
        format=voice.format, bytes=voice.bytes, duration_sec=voice.duration_sec,
        transcript=voice.transcript, created_at=voice.created_at,
    )


def wine_brief(wine: Wine | None) -> WineBrief | None:
    if wine is None:
        return None
    return WineBrief(id=wine.id, name=wine.name, producer=wine.producer, vintage=wine.vintage, type=wine.type)


def _tasting_photos(session: Session, tasting_id: str) -> list[Photo]:
    return list(session.exec(
        select(Photo).where(Photo.tasting_id == tasting_id).order_by(col(Photo.created_at), col(Photo.id))
    ).all())


def _tasting_voices(session: Session, tasting_id: str) -> list[VoiceMemo]:
    return list(session.exec(
        select(VoiceMemo).where(VoiceMemo.tasting_id == tasting_id).order_by(col(VoiceMemo.created_at), col(VoiceMemo.id))
    ).all())


def related_ids(session: Session, tasting_id: str) -> list[str]:
    photo_ids = session.exec(select(Photo.id).where(Photo.tasting_id == tasting_id)).all()
    voice_ids = session.exec(select(VoiceMemo.id).where(VoiceMemo.tasting_id == tasting_id)).all()
    return [tasting_id, *photo_ids, *voice_ids]


def _thumb_url(session: Session, tasting_id: str, wine: Wine | None) -> str | None:
    photos = _tasting_photos(session, tasting_id)
    label = next((p for p in photos if p.kind == "label"), None) or (photos[0] if photos else None)
    if label:
        return media_url(label.thumb_path)
    if wine and wine.cover_photo_id:
        cover = session.get(Photo, wine.cover_photo_id)
        if cover:
            return media_url(cover.thumb_path)
    return None


def tasting_summary(session: Session, tasting: Tasting) -> TastingSummary:
    wine = session.get(Wine, tasting.wine_id) if tasting.wine_id else None
    pending = session.exec(
        select(func.count()).select_from(Job).where(
            col(Job.target_id).in_(related_ids(session, tasting.id)), col(Job.status).in_(ACTIVE_STATUSES)
        )
    ).one()
    return TastingSummary(
        id=tasting.id, status=tasting.status, tasted_at=tasting.tasted_at, rating=tasting.rating,
        repurchase=tasting.repurchase, price_band=tasting.price_band, summary=tasting.summary, wine=wine_brief(wine),
        thumb_url=_thumb_url(session, tasting.id, wine), pending_jobs=pending,
    )


def tasting_detail(session: Session, tasting: Tasting) -> TastingDetail:
    summary = tasting_summary(session, tasting)
    jobs = session.exec(
        select(Job).where(col(Job.target_id).in_(related_ids(session, tasting.id))).order_by(col(Job.id))
    ).all()
    return TastingDetail(
        **summary.model_dump(),
        sweetness=tasting.sweetness, acidity=tasting.acidity, tannin=tasting.tannin,
        body=tasting.body, finish=tasting.finish, aromas=list(tasting.aromas or []),
        food_pairing=tasting.food_pairing, note=tasting.note, transcript=tasting.transcript,
        user_edited=list(tasting.user_edited or []),
        photos=[photo_out(p) for p in _tasting_photos(session, tasting.id)],
        voice_memos=[voice_out(v) for v in _tasting_voices(session, tasting.id)],
        jobs=[JobOut(id=j.id or 0, kind=j.kind, target_id=j.target_id, status=j.status,
                     attempts=j.attempts, last_error=j.last_error) for j in jobs],
        wine_history=wine_history_out(session, tasting),
        created_at=tasting.created_at, updated_at=tasting.updated_at,
    )


# --- 재시음·내 와인 목록 (M8) ---
def _cover_thumb(session: Session, wine: Wine) -> str | None:
    cover = session.get(Photo, wine.cover_photo_id) if wine.cover_photo_id else None
    return media_url(cover.thumb_path) if cover else None


def wine_list_item(session: Session, wine: Wine, tastings: list[Tasting]) -> WineListItem:
    stats = stats_of(tastings)
    return WineListItem(
        id=wine.id, name=wine.name, producer=wine.producer, vintage=wine.vintage, type=wine.type,
        country=wine.country, region=wine.region, cover_thumb_url=_cover_thumb(session, wine),
        count=stats.count, avg_rating=stats.avg_rating, last_rating=stats.last_rating,
        last_tasted_at=stats.last_tasted_at,
    )


def lookup_match(session: Session, wine: Wine, tastings: list[Tasting]) -> LookupMatch:
    return LookupMatch(
        **wine_list_item(session, wine, tastings).model_dump(),
        tastings=[
            LookupTasting(id=t.id, status=t.status, tasted_at=t.tasted_at, rating=t.rating, summary=t.summary,
                          price_band=t.price_band, repurchase=t.repurchase)
            for t in tastings
        ],
    )


def wine_history_out(session: Session, tasting: Tasting) -> WineHistory | None:
    history = history_of(session, tasting)
    if history is None:
        return None
    last = history.previous[0] if history.previous else None  # 최신순이므로 첫 번째가 바로 전
    ratings = [t.rating for t in history.others if t.rating is not None]
    return WineHistory(
        others_count=len(history.others),
        previous_count=len(history.previous),
        last=LastTasting(id=last.id, tasted_at=last.tasted_at, rating=last.rating) if last else None,
        avg_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        other_vintages=[wine_list_item(session, w, ts) for w, ts in history.other_vintages],
    )


def wine_out(session: Session, wine: Wine) -> WineOut:
    tastings = session.exec(
        select(Tasting).where(Tasting.wine_id == wine.id).order_by(col(Tasting.tasted_at).desc(), col(Tasting.id).desc())
    ).all()
    cover = session.get(Photo, wine.cover_photo_id) if wine.cover_photo_id else None
    return WineOut(
        id=wine.id, name=wine.name, producer=wine.producer, vintage=wine.vintage, country=wine.country,
        region=wine.region, grapes=list(wine.grapes or []), type=wine.type, abv=wine.abv,
        cover_thumb_url=media_url(cover.thumb_path) if cover else None,
        cover_url=media_url(cover.path) if cover else None,
        tastings=[wine_tasting(session, t) for t in tastings],
        created_at=wine.created_at, updated_at=wine.updated_at,
    )


def wine_tasting(session: Session, tasting: Tasting) -> WineTasting:
    return WineTasting(
        **tasting_summary(session, tasting).model_dump(),
        sweetness=tasting.sweetness, acidity=tasting.acidity, tannin=tasting.tannin, body=tasting.body,
        finish=tasting.finish, aromas=list(tasting.aromas or []), food_pairing=tasting.food_pairing,
    )
