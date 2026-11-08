"""DB 테이블 정의. 바꾸면 Alembic 마이그레이션을 새로 만든다 (server/migrations)."""

from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, Column, Index
from sqlmodel import Field, SQLModel

from .timeutil import utc_now

# 제약 조건 이름을 일정하게 만들어 마이그레이션에서 다루기 쉽게 한다
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

WINE_TYPES = ("red", "white", "rose", "sparkling", "dessert", "fortified")
TASTING_STATUSES = ("draft", "complete")
REPURCHASE_VALUES = ("yes", "maybe", "no")
# 1만원 미만, 1~2만원대, 3~4만원대, 5~9만원대, 10만원 이상
PRICE_BANDS = ("under_10k", "10k_30k", "30k_50k", "50k_100k", "over_100k")
PHOTO_KINDS = ("label", "bottle", "other")
JOB_KINDS = ("label", "transcribe", "structure")
# AI 호출 기록 종류: 작업 + 매장에서 찾아보기(lookup) + 주문내역 분석(import, M12) + 취향 분석(insight, M14)
AI_CALL_KINDS = (*JOB_KINDS, "lookup", "import", "insight")
JOB_STATUSES = ("queued", "running", "done", "failed")
# label: 라벨 인식이 자동으로 만든 와인, manual: 사용자가 직접 입력한 와인
WINE_SOURCES = ("label", "manual")
# 셀러에 넣은 방법: 직접 입력, 병 사진, 주문내역 가져오기(M12)
CELLAR_SOURCES = ("manual", "photo", "import")
TASTE_LEVEL_FIELDS = ("sweetness", "acidity", "tannin", "body", "finish")


def _in(column: str, values: tuple[str, ...], nullable: bool = False) -> str:
    listed = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({listed})"
    return f"{column} IS NULL OR {expr}" if nullable else expr


class Wine(SQLModel, table=True):
    __tablename__ = "wine"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint(_in("type", WINE_TYPES, nullable=True), name="type"),
        CheckConstraint(_in("source", WINE_SOURCES), name="source"),
    )

    id: str = Field(primary_key=True, max_length=36)
    # 라벨 인식이 만든 와인은 기록이 모두 다른 와인으로 옮겨지면 지운다 (직접 입력한 것은 남김)
    source: str = Field(default="manual", sa_column_kwargs={"server_default": "manual"})
    name: str | None = None
    producer: str | None = None
    vintage: int | None = None  # None = 논빈티지(NV) 또는 모름
    country: str | None = None
    region: str | None = None
    grapes: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    type: str | None = None
    abv: float | None = None
    # 생산자·이름·빈티지를 정규화한 값. 같은 와인을 찾는 데 쓴다.
    match_key: str | None = Field(default=None, index=True)
    cover_photo_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class CellarItem(SQLModel, table=True):
    """셀러(가지고 있는 와인). ID는 폰이 만든 UUID. 다 마시면 수량 0으로 '지난 와인'이 된다."""

    __tablename__ = "cellar_item"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint(_in("source", CELLAR_SOURCES), name="source"),
        CheckConstraint("quantity >= 0", name="quantity"),
        CheckConstraint("price_krw IS NULL OR price_krw >= 0", name="price_krw"),
    )

    id: str = Field(primary_key=True, max_length=36)
    wine_id: str | None = Field(default=None, foreign_key="wine.id", index=True)  # 병 사진이면 라벨 인식 뒤에 채워짐
    quantity: int = 1
    price_krw: int | None = None  # 병당 가격(원)
    shop: str | None = None
    purchased_on: date | None = None
    memo: str | None = None
    source: str = "manual"
    import_key: str | None = Field(default=None, index=True)  # 같은 주문내역을 두 번 가져오지 않게 (M12)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Tasting(SQLModel, table=True):
    __tablename__ = "tasting"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint(_in("status", TASTING_STATUSES), name="status"),
        CheckConstraint(
            "rating IS NULL OR (rating >= 0.5 AND rating <= 5.0 AND rating * 2 = CAST(rating * 2 AS INTEGER))",
            name="rating",
        ),
        CheckConstraint(_in("repurchase", REPURCHASE_VALUES, nullable=True), name="repurchase"),
        CheckConstraint(_in("price_band", PRICE_BANDS, nullable=True), name="price_band"),
        *(CheckConstraint(f"{f} IS NULL OR {f} BETWEEN 1 AND 5", name=f) for f in TASTE_LEVEL_FIELDS),
    )

    id: str = Field(primary_key=True, max_length=36)  # 폰이 만든 UUID
    wine_id: str | None = Field(default=None, foreign_key="wine.id", index=True)
    cellar_item_id: str | None = Field(default=None, foreign_key="cellar_item.id", index=True)  # 셀러에서 '마시기'로 시작한 기록
    status: str = "draft"
    tasted_at: datetime = Field(default_factory=utc_now, index=True)
    rating: float | None = None
    repurchase: str | None = None
    price_band: str | None = None  # 이번 병의 가격대 (PRICE_BANDS)
    sweetness: int | None = None
    acidity: int | None = None
    tannin: int | None = None
    body: int | None = None
    finish: int | None = None
    aromas: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    food_pairing: str | None = None
    summary: str | None = None
    note: str | None = None  # 사용자가 직접 쓴 맛 메모 (AI 정리의 주 입력)
    transcript: str | None = None  # 이 기록의 모든 녹음을 합친 받아쓰기
    # 사용자가 직접 입력한 항목. AI 정리가 이 항목은 덮어쓰지 않는다.
    user_edited: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Photo(SQLModel, table=True):
    __tablename__ = "photo"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint(_in("kind", PHOTO_KINDS), name="kind"),
        # 기록의 사진이거나 셀러 항목의 병 사진이거나, 둘 중 하나
        CheckConstraint("(tasting_id IS NULL) <> (cellar_item_id IS NULL)", name="owner"),
    )

    id: str = Field(primary_key=True, max_length=36)
    tasting_id: str | None = Field(default=None, foreign_key="tasting.id", index=True)
    cellar_item_id: str | None = Field(default=None, foreign_key="cellar_item.id", index=True)
    kind: str = "label"
    path: str  # media 폴더 기준 상대 경로
    thumb_path: str
    width: int
    height: int
    bytes: int
    created_at: datetime = Field(default_factory=utc_now)


class VoiceMemo(SQLModel, table=True):
    __tablename__ = "voice_memo"  # type: ignore[assignment]

    id: str = Field(primary_key=True, max_length=36)
    tasting_id: str = Field(foreign_key="tasting.id", index=True)
    audio_path: str  # 원본 녹음, media 폴더 기준 상대 경로
    format: str
    bytes: int
    duration_sec: float | None = None
    transcript: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class Job(SQLModel, table=True):
    __tablename__ = "job"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint(_in("kind", JOB_KINDS), name="kind"),
        CheckConstraint(_in("status", JOB_STATUSES), name="status"),
        Index("ix_job_status_next_run_at", "status", "next_run_at"),
    )

    id: int | None = Field(default=None, primary_key=True)
    kind: str
    target_id: str = Field(index=True)  # label: photo.id, transcribe: voice_memo.id, structure: tasting.id
    status: str = "queued"
    attempts: int = 0
    max_attempts: int = 5
    next_run_at: datetime = Field(default_factory=utc_now)
    last_error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AiCall(SQLModel, table=True):
    """AI 호출 기록. 비용(토큰)과 속도를 확인하는 데 쓴다."""

    __tablename__ = "ai_call"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint(_in("kind", AI_CALL_KINDS), name="kind"),)

    id: int | None = Field(default=None, primary_key=True)
    kind: str
    target_id: str = Field(index=True)
    provider: str  # openai | mlx | fake
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_ms: int
    ok: bool = True
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now, index=True)


class Insight(SQLModel, table=True):
    """취향 분석 결과 (3단계 M14). 날짜별로 남겨 취향이 어떻게 바뀌었는지 비교한다."""

    __tablename__ = "insight"  # type: ignore[assignment]

    id: str = Field(primary_key=True, max_length=36)
    generated_at: datetime = Field(default_factory=utc_now, index=True)
    based_on_count: int  # 분석에 쓴 기록 수
    provider: str
    model: str
    # summary, likes[], dislikes[], recommendations[{title, why, examples[], price_hint}], note
    content: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
