"""개발·테스트용 가짜 AI. 항상 같은 결과를 돌려준다 (API 키, 모델 없이 전체 흐름 확인용)."""

from datetime import date
from pathlib import Path

from .ai import CallInfo, LabelInfo, OrderItem, OrderParse, TasteProfile

FAKE_TRANSCRIPT = "체리와 바닐라 향이 나요. 산도가 높고 타닌은 부드러워요. 여운이 길어요. 스테이크랑 잘 맞았어요. 4점 반, 또 사고 싶어요."


class _Fake:
    provider_name = "fake"
    model_name = "fake"

    def _call(self) -> CallInfo:
        return CallInfo(provider="fake", model="fake", input_tokens=0, output_tokens=0)


class FakeLabelReader(_Fake):
    def read_label(self, image_path: Path) -> tuple[LabelInfo, CallInfo]:
        info = LabelInfo(
            name="테스트 와인",
            producer="Fake Winery",
            vintage=2020,
            country="France",
            region="Bordeaux",
            grapes=["Merlot", "Cabernet Sauvignon"],
            type="red",
            abv=13.5,
        )
        return info, self._call()


class FakeTranscriber(_Fake):
    def transcribe(self, audio_path: Path) -> tuple[str, CallInfo]:
        return FAKE_TRANSCRIPT, self._call()


class FakeStructurer(_Fake):
    def structure(self, transcript: str, wine: LabelInfo | None) -> tuple[TasteProfile, CallInfo]:
        profile = TasteProfile(
            sweetness=2,
            acidity=4,
            tannin=2,
            body=3,
            finish=4,
            aromas=["체리", "바닐라"],
            food_pairing="스테이크",
            summary="산도가 살아 있고 타닌이 부드러운 레드",
            rating_hint=4.5,
            repurchase_hint="yes",
            price_band_hint="10k_30k",
        )
        return profile, self._call()


class FakeOrderParser(_Fake):
    """정해진 주문 두 줄(와인 1, 와인 아님 1)을 돌려준다. 테스트에서 받은 글을 확인할 수 있게 남긴다."""

    def __init__(self) -> None:
        self.last_text: str | None = None

    def parse_order(self, text: str) -> tuple[OrderParse, CallInfo]:
        self.last_text = text
        parse = OrderParse(
            shop="테스트몰",
            ordered_on=date(2026, 11, 1),
            items=[
                OrderItem(name="테스트 와인", producer="Fake Winery", vintage=2020, quantity=2, unit_price_krw=25000,
                          type="red", country="France"),
                OrderItem(name="와인 오프너", quantity=1, unit_price_krw=8000, is_wine=False),
            ],
        )
        return parse, self._call()
