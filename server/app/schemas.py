"""API 요청·응답 형식."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer, field_validator

from .timeutil import iso_utc

UTCDateTime = Annotated[datetime, PlainSerializer(iso_utc, return_type=str)]
Level = Annotated[int, Field(ge=1, le=5)]
WineType = Literal["red", "white", "rose", "sparkling", "dessert", "fortified"]
Repurchase = Literal["yes", "maybe", "no"]
PriceBand = Literal["under_10k", "10k_30k", "30k_50k", "50k_100k", "over_100k"]
TastingStatus = Literal["draft", "complete"]
CellarSource = Literal["manual", "photo", "import"]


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
    cellar_item_id: str | None = None  # 셀러에서 '마시기'로 시작한 기록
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
    tasting_id: str | None
    cellar_item_id: str | None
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


class WineListItem(WineBrief):
    """내 와인 목록 한 줄: 와인 요약 + 내 기록 통계 (기존 와인 고르기, 찾아보기 후보)."""

    country: str | None
    region: str | None
    cover_thumb_url: str | None
    count: int  # 기록 수
    avg_rating: float | None
    last_rating: float | None
    last_tasted_at: UTCDateTime | None


class LastTasting(BaseModel):
    id: str
    tasted_at: UTCDateTime
    rating: float | None


class WineHistory(BaseModel):
    """기록 화면의 '전에 마신 와인이에요': 같은 와인의 다른 기록과 다른 빈티지."""

    others_count: int  # 이 기록을 뺀 같은 와인의 기록 수
    previous_count: int  # 그중 이 기록보다 먼저 마신 수 (이번이 previous_count + 1번째)
    last: LastTasting | None  # 이 기록 바로 전에 마신 기록
    avg_rating: float | None  # 다른 기록들의 평균 별점
    other_vintages: list[WineListItem]


class WineCandidate(BaseModel):
    wine: WineListItem
    reason: Literal["same", "other_vintage", "similar"]
    score: float


class LookupTasting(BaseModel):
    id: str
    status: str
    tasted_at: UTCDateTime
    rating: float | None
    summary: str | None
    price_band: str | None
    repurchase: str | None


class LookupMatch(WineListItem):
    tastings: list[LookupTasting]
    cellar_quantity: int  # 셀러에 남은 병 수


class LabelRead(BaseModel):
    name: str | None
    producer: str | None
    vintage: int | None
    country: str | None
    region: str | None
    grapes: list[str]
    type: str | None


class LookupOut(BaseModel):
    """매장에서 찾아보기 결과. 아무것도 저장하지 않는다."""

    label: LabelRead | None  # 라벨을 못 읽었으면 None
    exact: LookupMatch | None
    other_vintages: list[LookupMatch]
    similar: list[LookupMatch]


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
    wine_history: WineHistory | None  # 와인이 정해졌을 때만
    cellar_item_id: str | None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class TastingPage(BaseModel):
    items: list[TastingSummary]
    next_cursor: str | None


class SearchPage(BaseModel):
    items: list[TastingSummary]
    total: int
    next_offset: int | None


class FacetOut(BaseModel):
    key: str  # 필터로 보낼 값 (종류는 red 등, 국가·품종은 표기를 묶은 기준 글자)
    label: str
    count: int  # 이 값을 가진 기록 수


class FacetsOut(BaseModel):
    types: list[FacetOut]
    countries: list[FacetOut]
    grapes: list[FacetOut]
    aliases: list[list[str]]  # [바꿀 표기, 기준 표기] — 폰의 오프라인 검색이 같은 규칙을 쓰도록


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
    cellar_quantity: int  # 셀러에 남은 병 수
    tastings: list[WineTasting]
    created_at: UTCDateTime
    updated_at: UTCDateTime


# --- 셀러 (M11) ---
class CellarIn(BaseModel):
    """PUT /api/cellar/{id}: 보낸 항목만 바꾼다 (없으면 새로 만든다)."""

    model_config = ConfigDict(extra="forbid")

    wine_id: str | None = None
    quantity: Annotated[int, Field(ge=0, le=999)] | None = None
    price_krw: Annotated[int, Field(ge=0, le=100_000_000)] | None = None
    shop: Annotated[str, Field(max_length=100)] | None = None
    purchased_on: date | None = None
    memo: Annotated[str, Field(max_length=500)] | None = None
    source: CellarSource | None = None
    import_key: Annotated[str, Field(max_length=64)] | None = None  # 주문내역에서 가져온 항목 (같은 주문 알아보기)

    @field_validator("shop", "memo")
    @classmethod
    def _strip_texts(cls, value: str | None) -> str | None:
        return _clean_text(value)


class CellarItemOut(BaseModel):
    id: str
    wine: WineBrief | None
    quantity: int
    price_krw: int | None
    shop: str | None
    purchased_on: date | None
    memo: str | None
    source: str
    thumb_url: str | None  # 이 항목의 병 사진, 없으면 와인 대표 사진
    pending_jobs: int  # 라벨 인식 중
    created_at: UTCDateTime
    updated_at: UTCDateTime


class CellarDetail(CellarItemOut):
    photos: list[PhotoOut]
    jobs: list[JobOut]
    wine_stats: WineListItem | None  # 이 와인의 내 기록 수·평균·지난번
    drunk: list[TastingSummary]  # 이 셀러 항목에서 '마시기'로 남긴 기록


# --- 주문내역 가져오기 (M12) ---
class ImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1, max_length=20000)]


class ImportMatch(BaseModel):
    wine: WineListItem
    reason: Literal["exact", "similar"]  # 같은 와인 / 비슷한 와인(사용자가 고름)


class ImportItemOut(BaseModel):
    name: str
    producer: str | None
    vintage: int | None
    quantity: int
    price_krw: int | None  # 병당
    is_wine: bool
    type: str | None
    country: str | None
    import_key: str
    already_imported: bool  # 같은 주문을 이미 셀러에 넣음
    match: ImportMatch | None  # 내 와인 중 같은·비슷한 와인


class ImportPreview(BaseModel):
    """미리보기만. 아무것도 저장하지 않는다 (등록은 폰이 셀러 항목을 만들어 올린다)."""

    shop: str | None
    ordered_on: date | None
    redacted: int  # 개인정보라서 지우거나 가린 곳 수
    items: list[ImportItemOut]


# --- 통계 (3단계 M13) ---
class StatGroup(BaseModel):
    key: str  # 검색 필터 값 (종류는 red 등, 국가·품종은 표기를 묶은 기준 글자)
    label: str
    count: int  # 기록 수
    avg_rating: float | None


class StatMonth(BaseModel):
    month: str  # "2026-11" (폰의 시간대 기준)
    count: int
    avg_rating: float | None


class StatBand(BaseModel):
    band: PriceBand
    count: int
    avg_rating: float | None


class TasteAvg(BaseModel):
    sweetness: float | None
    acidity: float | None
    tannin: float | None
    body: float | None
    finish: float | None
    count: int  # 맛 수치가 하나라도 있는 기록 수


class ValueWineOut(BaseModel):
    wine: WineBrief
    count: int
    avg_rating: float
    price_krw: int | None  # 셀러 병당 가격 (평균, 100원 단위)
    price_band: PriceBand | None  # 셀러 가격이 없을 때 기록에 적은 가격대
    price_source: Literal["cellar", "band"] | None


class StatsOut(BaseModel):
    period: Literal["all", "year", "3m"]
    since: date | None  # 기간 시작일 (폰의 시간대 기준, 전체면 없음)
    generated_at: UTCDateTime
    tastings: int  # 와인이 연결된 기록 수 (= 마신 병수)
    no_wine: int  # 와인 정보가 없어 뺀 기록 수
    rated: int
    avg_rating: float | None
    wines: int  # 마신 와인 가짓수
    repurchase_yes: int
    repurchase_answered: int
    months: list[StatMonth]
    types: list[StatGroup]
    countries: list[StatGroup]
    grapes: list[StatGroup]
    taste: TasteAvg
    price_bands: list[StatBand]
    price_unknown: int  # 가격을 알 수 없는 기록 수
    value: list[ValueWineOut]  # 별점 있는 와인, 병당 가격이 낮은 순 (가격 없는 것은 맨 뒤)


# --- 취향 분석 (3단계 M14) ---
class RecommendationOut(BaseModel):
    title: str  # 스타일·품종·산지
    why: str
    examples: list[str]
    price_hint: str | None


class InsightContent(BaseModel):
    summary: str
    likes: list[str]
    dislikes: list[str]
    recommendations: list[RecommendationOut]
    note: str | None = None


class InsightItemOut(BaseModel):
    id: str
    generated_at: UTCDateTime
    based_on_count: int  # 분석에 쓴 기록 수
    model: str
    content: InsightContent


class InsightsPage(BaseModel):
    items: list[InsightItemOut]  # 최신순
    tastings: int  # 지금 분석에 쓸 수 있는 기록 수 (와인이 연결된 것)
    rated: int  # 그중 별점 있는 기록 수
    min_rated: int  # 분석에 필요한 별점 있는 기록 수
    new_since: int  # 마지막 분석 뒤에 새로 쓰거나 고친 기록 수
