"""AI 기능의 공통 인터페이스와 제공자 선택.

M2: 가짜(fake) 제공자만 있다. openai / claude / mlx 는 M3에서 연결하며,
그 전까지 해당 작업은 실패시키지 않고 대기열에서 기다리게 둔다.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..config import Settings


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
    # 말 속에 별점·재구매 의향이 있으면 채운다 (사용자 확인용 제안)
    rating_hint: float | None = None
    repurchase_hint: str | None = None


class LabelReader(Protocol):
    def read_label(self, image_path: Path) -> LabelInfo: ...


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> str: ...


class Structurer(Protocol):
    def structure(self, transcript: str, wine: LabelInfo | None) -> TasteProfile: ...


@dataclass
class Providers:
    label_reader: LabelReader | None
    transcriber: Transcriber | None
    structurer: Structurer | None
    ai_provider: str
    transcriber_name: str


def build_providers(settings: Settings) -> Providers:
    from .ai_fake import FakeLabelReader, FakeStructurer, FakeTranscriber

    ai = settings.ai_provider.strip().lower()
    stt = settings.transcriber.strip().lower()

    label_reader: LabelReader | None = None
    structurer: Structurer | None = None
    transcriber: Transcriber | None = None

    if ai == "fake":
        label_reader, structurer = FakeLabelReader(), FakeStructurer()
    if stt == "fake":
        transcriber = FakeTranscriber()

    return Providers(label_reader, transcriber, structurer, ai_provider=ai, transcriber_name=stt)
