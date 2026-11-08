"""AI 기능의 공통 인터페이스와 제공자 선택.

- 라벨 인식·맛 평가 정리·주문내역 분석·취향 분석: openai | fake
- 받아쓰기: mlx (맥미니 Whisper) | fake
쓸 수 없는 제공자(키 없음, 맥이 아님)는 None이 되고, 그 작업은 대기열에서 기다린다.
"""

import importlib.util
import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

from ..config import Settings

log = logging.getLogger("wine_diary.ai")


@dataclass
class LabelInfo:
    name: str | None = None
    producer: str | None = None
    vintage: int | None = None
    country: str | None = None
    region: str | None = None
    grapes: list[str] = field(default_factory=list)
    type: str | None = None
    abv: float | None = None


@dataclass
class TasteProfile:
    sweetness: int | None = None
    acidity: int | None = None
    tannin: int | None = None
    body: int | None = None
    finish: int | None = None
    aromas: list[str] = field(default_factory=list)
    food_pairing: str | None = None
    summary: str | None = None
    # 말 속에 별점·재구매 의향·가격이 있으면 채운다 (사용자 확인용 제안)
    rating_hint: float | None = None
    repurchase_hint: str | None = None
    price_band_hint: str | None = None


@dataclass
class OrderItem:
    """주문내역의 상품 한 줄 (M12)."""

    name: str
    producer: str | None = None
    vintage: int | None = None
    quantity: int = 1
    unit_price_krw: int | None = None  # 병당 가격
    is_wine: bool = True  # 잔·오프너·배송비 같은 것은 False
    type: str | None = None
    country: str | None = None


@dataclass
class OrderParse:
    shop: str | None = None
    ordered_on: date | None = None
    items: list[OrderItem] = field(default_factory=list)


@dataclass
class Recommendation:
    """다음에 살 와인 추천 하나 (M14)."""

    title: str  # 스타일·품종·산지 (예: 뉴질랜드 피노 누아)
    why: str  # 내 기록과 이어지는 이유
    examples: list[str] = field(default_factory=list)  # 예시 와인 이름 (생산자 + 이름)
    price_hint: str | None = None  # 가격대 (예: 2~4만원대)


@dataclass
class TasteInsight:
    """취향 분석 결과 (M14)."""

    summary: str
    likes: list[str] = field(default_factory=list)
    dislikes: list[str] = field(default_factory=list)
    recommendations: list[Recommendation] = field(default_factory=list)
    note: str | None = None  # 기록이 적거나 치우쳤을 때 한마디


@dataclass
class CallInfo:
    """AI 호출 한 번의 기록 (비용 확인용)."""

    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LabelReader(Protocol):
    provider_name: str
    model_name: str

    def read_label(self, image_path: Path) -> tuple[LabelInfo, CallInfo]: ...


class Transcriber(Protocol):
    provider_name: str
    model_name: str

    def transcribe(self, audio_path: Path) -> tuple[str, CallInfo]: ...


class Structurer(Protocol):
    provider_name: str
    model_name: str

    def structure(self, transcript: str, wine: LabelInfo | None) -> tuple[TasteProfile, CallInfo]: ...


class OrderParser(Protocol):
    provider_name: str
    model_name: str

    def parse_order(self, text: str) -> tuple[OrderParse, CallInfo]: ...


class TasteAnalyzer(Protocol):
    provider_name: str
    model_name: str

    def analyze_taste(self, records: str) -> tuple[TasteInsight, CallInfo]: ...


@dataclass
class Providers:
    label_reader: LabelReader | None
    transcriber: Transcriber | None
    structurer: Structurer | None
    ai_provider: str
    transcriber_name: str
    problems: list[str] = field(default_factory=list)  # 쓸 수 없는 이유 (상태 확인 화면에 표시)
    order_parser: OrderParser | None = None  # 주문내역 분석 (M12)
    taste_analyzer: TasteAnalyzer | None = None  # 취향 분석 (M14)


def mlx_available() -> bool:
    return importlib.util.find_spec("mlx_whisper") is not None


def build_providers(settings: Settings) -> Providers:
    from .ai_fake import FakeLabelReader, FakeOrderParser, FakeStructurer, FakeTasteAnalyzer, FakeTranscriber

    ai = settings.ai_provider.strip().lower()
    stt = settings.transcriber.strip().lower()
    problems: list[str] = []

    label_reader: LabelReader | None = None
    structurer: Structurer | None = None
    transcriber: Transcriber | None = None
    order_parser: OrderParser | None = None
    taste_analyzer: TasteAnalyzer | None = None

    if ai == "fake":
        label_reader, structurer, order_parser = FakeLabelReader(), FakeStructurer(), FakeOrderParser()
        taste_analyzer = FakeTasteAnalyzer()
    elif ai == "openai":
        key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
        if key:
            from .ai_openai import OpenAIProvider

            provider = OpenAIProvider(
                api_key=key,
                model=settings.openai_model,
                reasoning_effort=settings.openai_reasoning_effort,
                timeout=settings.openai_timeout_seconds,
            )
            label_reader = structurer = order_parser = taste_analyzer = provider
        else:
            problems.append("OPENAI_API_KEY가 비어 있음")
    else:
        problems.append(f"지원하지 않는 AI_PROVIDER: {ai}")

    if stt == "fake":
        transcriber = FakeTranscriber()
    elif stt == "mlx":
        if mlx_available():
            from .ai_mlx import MlxTranscriber

            transcriber = MlxTranscriber(model=settings.whisper_model)
        else:
            problems.append("mlx-whisper를 쓸 수 없음 (Apple Silicon 맥 전용)")
    else:
        problems.append(f"지원하지 않는 TRANSCRIBER: {stt}")

    for problem in problems:
        log.warning("AI 제공자 문제: %s", problem)
    return Providers(label_reader, transcriber, structurer, ai_provider=ai, transcriber_name=stt, problems=problems,
                     order_parser=order_parser, taste_analyzer=taste_analyzer)
