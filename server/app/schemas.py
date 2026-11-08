"""API 요청·응답 형식."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .timeutil import iso_utc

UTCDateTime = Annotated[datetime, PlainSerializer(iso_utc, return_type=str)]
Level = Annotated[int, Field(ge=1, le=5)]
WineType = Literal["red", "white", "rose", "sparkling", "dessert", "fortified"]
Repurchase = Literal["yes", "maybe", "no"]
PriceBand = Literal["under_10k", "10k_30k", "30k_50k", "50k_100k", "over_100k"]
TastingStatus = Literal["draft", "complete"]


def _check_rating(value: float | None) -> float | None:
    if value is None:
        return None
    if not (0.5 <= value <= 5.0) or not (value * 2).is_integer():
        raise ValueError("별점은 0.5~5.0 사이, 0.5 단위여야 합니다")
    return float(value)


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


# --- 요청 ---
class TastingIn(BaseModel):
    """PUT /api/tastings/{id}: 보낸 항목만 바꾼다 (없으면 새로 만든다)."""

    model_config = ConfigDict(extra="forbid")

    wine_id: str | None = None
    status: TastingStatus | None = None
    tasted_at: AwareDatetime | None = None
    rating: float | None = None
    repurchase: Repurchase | None = None
    price_band: PriceBand | None = None
    sweetness: Level | None = None
    acidity: Level | None = None
    tannin: Level | None = None
    body: Level | None = None
    finish: Level | None = None
    aromas: list[Annotated[str, Field(max_length=30)]] | None = Field(default=None, max_length=12)
    food_pairing: Annotated[str, Field(max_length=200)] | None = None
    summary: Annotated[str, Field(max_length=300)] | None = None
    # 직접 쓴 맛 메모. 바뀌면 AI가 다시 정리한다.
    note: Annotated[str, Field(max_length=2000)] | None = None

    @field_validator("rating")
    @classmethod
    def _rating_steps(cls, value: float | None) -> float | None:
        return _check_rating(value)

    @field_validator("food_pairing", "summary", "note")
    @classmethod
    def _strip_texts(cls, value: str | None) -> str | None:
        return _clean_text(value)


class WinePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=200)] | None = None
    producer: Annotated[str, Field(max_length=200)] | None = None
    vintage: Annotated[int, Field(ge=1800, le=2100)] | None = None
    country: Annotated[str, Field(max_length=100)] | None = None
    region: Annotated[str, Field(max_length=100)] | None = None
    grapes: list[Annotated[str, Field(max_length=60)]] | None = Field(default=None, max_length=10)
    type: WineType | None = None
    abv: Annotated[float, Field(ge=0, le=30)] | None = None

    @field_validator("name", "producer", "country", "region")
    @classmethod
    def _strip_texts(cls, value: str | None) -> str | None:
        return _clean_text(value)


# --- 응답 ---
class WineBrief(BaseModel):
    id: str
    name: str | None
    producer: str | None
    vintage: int | None
    type: str | None


class PhotoOut(BaseModel):
    id: str
    tasting_id: str
    kind: str
    url: str
    thumb_url: str
    width: int
    height: int
    bytes: int
    created_at: UTCDateTime


class VoiceOut(BaseModel):
    id: str
    tasting_id: str
    url: str
    format: str
    bytes: int
    duration_sec: float | None
    transcript: str | None
    created_at: UTCDateTime


class JobOut(BaseModel):
    id: int
    kind: str
    target_id: str
    status: str
    attempts: int
    last_error: str | None


class TastingSummary(BaseModel):
    id: str
    status: str
    tasted_at: UTCDateTime
    rating: float | None
    repurchase: str | None
    price_band: str | None
    summary: str | None
    wine: WineBrief | None
    thumb_url: str | None
    pending_jobs: int


class TastingDetail(TastingSummary):
    sweetness: int | None
    acidity: int | None
    tannin: int | None
    body: int | None
    finish: int | None
    aromas: list[str]
    food_pairing: str | None
    note: str | None
    transcript: str | None
    user_edited: list[str]
    photos: list[PhotoOut]
    voice_memos: list[VoiceOut]
    jobs: list[JobOut]
    created_at: UTCDateTime
    updated_at: UTCDateTime


class TastingPage(BaseModel):
    items: list[TastingSummary]
    next_cursor: str | None


class WineTasting(TastingSummary):
    """와인 상세 화면의 시음 기록: 요약 + 맛 프로필 (막대·향 태그)."""

    sweetness: int | None
    acidity: int | None
    tannin: int | None
    body: int | None
    finish: int | None
    aromas: list[str]
    food_pairing: str | None


class WineOut(BaseModel):
    id: str
    name: str | None
    producer: str | None
    vintage: int | None
    country: str | None
    region: str | None
    grapes: list[str]
    type: str | None
    abv: float | None
    cover_thumb_url: str | None
    cover_url: str | None  # 대표 라벨 사진 원본 (와인 상세 화면 위쪽)
    tastings: list[WineTasting]
    created_at: UTCDateTime
    updated_at: UTCDateTime
