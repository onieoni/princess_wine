"""기록 처리 흐름: 라벨 사진 → 와인 정보 / 녹음 → 받아쓰기 → 맛 평가 정리.

AI 결과를 DB에 반영하는 규칙
- 사용자가 직접 고친 항목(tasting.user_edited)은 AI가 덮어쓰지 않는다.
- 와인 정보는 비어 있는 항목만 채운다.
- 별점·재구매 의향은 비어 있을 때만 제안값으로 채운다.
"""

import time
import uuid
from collections.abc import Callable
from functools import partial
from typing import TypeVar

from sqlmodel import Session, col, select

from ..config import Settings
from ..models import (
    PRICE_BANDS,
    REPURCHASE_VALUES,
    TASTE_LEVEL_FIELDS,
    WINE_TYPES,
    AiCall,
    CellarItem,
    Job,
    Photo,
    Tasting,
    VoiceMemo,
    Wine,
)
from ..timeutil import utc_now
from .ai import CallInfo, LabelInfo, LabelReader, Providers, Structurer, TasteProfile, Transcriber
from .jobs import Handler, enqueue
from .matching import match_key

T = TypeVar("T")


def traced_call(session: Session, kind: str, target_id: str, provider: object,
                call: Callable[[], tuple[T, CallInfo]]) -> T:
    """AI 호출을 실행하고 모델·토큰·걸린 시간을 ai_call 테이블에 남긴다.
    실패도 남긴다 (작업 세션은 실패 시 되돌려지므로 별도 세션으로 기록)."""
    started = time.monotonic()
    try:
        result, info = call()
    except Exception as exc:
        with Session(session.get_bind()) as other:
            other.add(AiCall(
                kind=kind, target_id=target_id,
                provider=getattr(provider, "provider_name", "?"), model=getattr(provider, "model_name", "?"),
                duration_ms=int((time.monotonic() - started) * 1000), ok=False,
                error=f"{type(exc).__name__}: {exc}"[:500],
            ))
            other.commit()
        raise
    session.add(AiCall(
        kind=kind, target_id=target_id, provider=info.provider, model=info.model,
        input_tokens=info.input_tokens, output_tokens=info.output_tokens,
        duration_ms=int((time.monotonic() - started) * 1000), ok=True,
    ))
    return result

# AI 정리가 채우는 시음 항목
AI_TASTING_FIELDS = (*TASTE_LEVEL_FIELDS, "aromas", "food_pairing", "summary")
MAX_AROMAS = 12


def clean_tags(tags: list[str] | None) -> list[str]:
    result: list[str] = []
    for tag in tags or []:
        text = str(tag).strip()[:30]
        if text and text not in result:
            result.append(text)
    return result[:MAX_AROMAS]


def valid_level(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5 else None


def valid_rating(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = float(value)
        if 0.5 <= v <= 5.0 and (v * 2).is_integer():
            return v
    return None


# --- 라벨 인식 ---
def apply_label_result(session: Session, photo: Photo, info: LabelInfo) -> Wine | None:
    """라벨에서 읽은 와인을 사진의 주인(기록 또는 셀러 항목)에 연결한다."""
    owner: Tasting | CellarItem | None = (
        session.get(Tasting, photo.tasting_id) if photo.tasting_id
        else session.get(CellarItem, photo.cellar_item_id) if photo.cellar_item_id
        else None
    )
    if owner is None or not (info.name and info.name.strip()):
        return None  # 인식 실패: 사용자가 직접 입력하도록 둔다

    now = utc_now()
    key = match_key(info.producer, info.name, info.vintage)
    wine = session.get(Wine, owner.wine_id) if owner.wine_id else None
    if wine is None and key:
        wine = session.exec(select(Wine).where(Wine.match_key == key)).first()

    if wine is None:
        wine = Wine(
            id=str(uuid.uuid4()),
            source="label",
            name=info.name.strip(),
            producer=info.producer,
            vintage=info.vintage,
            country=info.country,
            region=info.region,
            grapes=clean_tags(info.grapes),
            type=info.type if info.type in WINE_TYPES else None,
            abv=info.abv,
            match_key=key,
        )
        session.add(wine)
        session.flush()  # 기록·셀러 항목이 이 와인을 가리키기 전에 와인을 먼저 저장 (외래 키)
    else:
        for name in ("name", "producer", "vintage", "country", "region", "abv"):
            if getattr(wine, name) in (None, "") and getattr(info, name) not in (None, ""):
                setattr(wine, name, getattr(info, name))
        if not wine.grapes and info.grapes:
            wine.grapes = clean_tags(info.grapes)
        if wine.type is None and info.type in WINE_TYPES:
            wine.type = info.type
        wine.match_key = match_key(wine.producer, wine.name, wine.vintage)

    if wine.cover_photo_id is None:
        wine.cover_photo_id = photo.id
    wine.updated_at = now
    if owner.wine_id is None:
        owner.wine_id = wine.id
        owner.updated_at = now
    return wine


def handle_label(session: Session, job: Job, *, reader: LabelReader, settings: Settings) -> None:
    photo = session.get(Photo, job.target_id)
    if photo is None:
        return
    path = settings.media_path / photo.path
    info = traced_call(session, "label", photo.id, reader, lambda: reader.read_label(path))
    apply_label_result(session, photo, info)


# --- 받아쓰기 ---
def apply_transcript(session: Session, voice: VoiceMemo, text: str, *, max_attempts: int = 5) -> None:
    voice.transcript = text.strip()
    tasting = session.get(Tasting, voice.tasting_id)
    if tasting is None:
        return
    session.flush()
    memos = session.exec(
        select(VoiceMemo)
        .where(VoiceMemo.tasting_id == tasting.id)
        .order_by(col(VoiceMemo.created_at), col(VoiceMemo.id))
    ).all()
    tasting.transcript = "\n".join(m.transcript for m in memos if m.transcript) or None
    tasting.updated_at = utc_now()
    if structuring_text(tasting):
        enqueue(session, "structure", tasting.id, max_attempts=max_attempts)


def handle_transcribe(session: Session, job: Job, *, transcriber: Transcriber, settings: Settings) -> None:
    voice = session.get(VoiceMemo, job.target_id)
    if voice is None:
        return
    path = settings.media_path / voice.audio_path
    text = traced_call(session, "transcribe", voice.id, transcriber, lambda: transcriber.transcribe(path))
    apply_transcript(session, voice, text, max_attempts=settings.job_max_attempts)


# --- 맛 평가 정리 ---
def structuring_text(tasting: Tasting) -> str:
    """AI 정리에 넘길 글: 직접 쓴 메모 + 녹음 받아쓰기."""
    parts = (tasting.note, tasting.transcript)
    return "\n".join(p.strip() for p in parts if p and p.strip())


def apply_structure_result(tasting: Tasting, profile: TasteProfile) -> None:
    edited = set(tasting.user_edited or [])
    for name in TASTE_LEVEL_FIELDS:
        if name not in edited:
            setattr(tasting, name, valid_level(getattr(profile, name)))
    if "aromas" not in edited:
        tasting.aromas = clean_tags(profile.aromas)
    for name in ("food_pairing", "summary"):
        if name not in edited:
            value = getattr(profile, name)
            setattr(tasting, name, value.strip() if isinstance(value, str) and value.strip() else None)

    rating = valid_rating(profile.rating_hint)
    if rating is not None and tasting.rating is None and "rating" not in edited:
        tasting.rating = rating
    if profile.repurchase_hint in REPURCHASE_VALUES and tasting.repurchase is None and "repurchase" not in edited:
        tasting.repurchase = profile.repurchase_hint
    if profile.price_band_hint in PRICE_BANDS and tasting.price_band is None and "price_band" not in edited:
        tasting.price_band = profile.price_band_hint
    tasting.updated_at = utc_now()


def wine_info(wine: Wine | None) -> LabelInfo | None:
    if wine is None:
        return None
    return LabelInfo(
        name=wine.name, producer=wine.producer, vintage=wine.vintage, country=wine.country,
        region=wine.region, grapes=list(wine.grapes or []), type=wine.type, abv=wine.abv,
    )


def handle_structure(session: Session, job: Job, *, structurer: Structurer) -> None:
    tasting = session.get(Tasting, job.target_id)
    text = structuring_text(tasting) if tasting else ""
    if tasting is None or not text:
        return
    wine = session.get(Wine, tasting.wine_id) if tasting.wine_id else None
    info = wine_info(wine)
    profile = traced_call(session, "structure", tasting.id, structurer,
                          lambda: structurer.structure(text, info))
    apply_structure_result(tasting, profile)


def make_handlers(providers: Providers, settings: Settings) -> dict[str, Handler]:
    handlers: dict[str, Handler] = {}
    if providers.label_reader:
        handlers["label"] = partial(handle_label, reader=providers.label_reader, settings=settings)
    if providers.transcriber:
        handlers["transcribe"] = partial(handle_transcribe, transcriber=providers.transcriber, settings=settings)
    if providers.structurer:
        handlers["structure"] = partial(handle_structure, structurer=providers.structurer)
    return handlers
