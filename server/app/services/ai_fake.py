"""개발·테스트용 가짜 AI. 항상 같은 결과를 돌려준다 (API 키, 모델 없이 전체 흐름 확인용)."""

from pathlib import Path

from .ai import LabelInfo, TasteProfile

FAKE_TRANSCRIPT = "체리와 바닐라 향이 나요. 산도가 높고 타닌은 부드러워요. 여운이 길어요. 스테이크랑 잘 맞았어요. 4점 반, 또 사고 싶어요."


class FakeLabelReader:
    def read_label(self, image_path: Path) -> LabelInfo:
        return LabelInfo(
            name="테스트 와인",
            producer="Fake Winery",
            vintage=2020,
            country="France",
            region="Bordeaux",
            grapes=["Merlot", "Cabernet Sauvignon"],
            type="red",
            abv=13.5,
        )


class FakeTranscriber:
    def transcribe(self, audio_path: Path) -> str:
        return FAKE_TRANSCRIPT


class FakeStructurer:
    def structure(self, transcript: str, wine: LabelInfo | None) -> TasteProfile:
        return TasteProfile(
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
        )
