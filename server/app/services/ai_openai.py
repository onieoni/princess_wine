"""OpenAI로 라벨 인식, 맛 평가 정리, 주문내역 분석, 취향 분석. 응답은 JSON 스키마(구조화 출력)로 받는다."""

import base64
import io
from datetime import date
from pathlib import Path
from typing import Any, Literal

from openai import OpenAI
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from .ai import CallInfo, LabelInfo, OrderItem, OrderParse, Recommendation, TasteInsight, TasteProfile

LABEL_IMAGE_MAX_SIDE = 1536

LABEL_INSTRUCTIONS = """\
너는 와인 라벨을 읽는 도우미다. 사진 속 와인 라벨(앞면이나 뒷면)에서 정보를 뽑는다.

규칙
- 라벨에 보이거나 라벨 내용으로 확실히 알 수 있는 것만 채운다. 모르면 null, 목록은 빈 목록. 추측하지 않는다.
- name: 와인 이름(퀴베 이름). 라벨에 적힌 원래 표기 그대로. 따로 와인 이름이 없고 생산자 이름이 곧 와인 이름이면 생산자 이름을 쓴다.
- producer: 생산자, 와이너리, 샤토 이름. 원래 표기 그대로.
- vintage: 수확 연도(4자리 정수). 논빈티지(NV)이거나 보이지 않으면 null.
- country, region: 한국어 통용 표기. 예: 프랑스/보르도, 이탈리아/토스카나, 미국/나파 밸리, 칠레/마이포 밸리.
- grapes: 품종의 한국어 통용 표기. 예: 카베르네 소비뇽, 메를로, 피노 누아, 샤르도네, 소비뇽 블랑, 시라. \
라벨에 없으면 원산지 규정으로 확실할 때만 채운다 (예: 샤블리 → 샤르도네).
- type: red, white, rose, sparkling, dessert, fortified 중 하나. 확실하지 않으면 null.
- abv: 알코올 도수(%) 숫자가 보이면.
- 사진에 와인 라벨이 없으면 is_wine_label=false로 하고 나머지는 비운다.
"""

STRUCTURE_INSTRUCTIONS = """\
너는 와인 테이스팅 노트를 정리하는 도우미다. 사용자가 와인을 마시며 말한 것을 받아쓴 글(음성 인식 오류가 있을 수 있음)을 항목별로 정리한다.

규칙
- 사용자가 말한 내용만 근거로 한다. 말하지 않은 항목은 null, 목록은 빈 목록.
- 음성 인식 오류로 보이는 와인 용어는 문맥에 맞게 바로잡아 이해한다 (예: 타닝→타닌, 바디 감→바디감).
- sweetness(당도), acidity(산도), tannin(타닌), body(바디), finish(여운): 1~5 정수. \
1=매우 낮음·약함·짧음, 3=보통, 5=매우 높음·강함·긺. \
예: 드라이하다→당도 1, 산도가 꽤 높다→산도 4, 타닌이 부드럽다→타닌 2, 묵직하다→바디 4~5, 여운이 길다→여운 4.
- aromas: 향과 맛 표현을 짧은 한국어 명사로, 최대 8개. 예: 체리, 블랙커런트, 바닐라, 오크, 가죽, 꽃, 시트러스, 미네랄.
- food_pairing: 같이 먹었거나 어울린다고 말한 음식. 없으면 null.
- summary: 사용자의 인상을 담은 한 줄 총평. 한국어 메모체, 40자 이내.
- rating_hint: 사용자가 점수를 말했을 때만. 0.5~5.0, 0.5 단위 (예: 4점 반→4.5, 별 네 개→4.0).
- repurchase_hint: 다시 사겠다면 yes, 글쎄·모르겠다면 maybe, 안 사겠다면 no. 말하지 않았으면 null.
- price_band_hint: 산 가격을 말했을 때만. 1만원 미만 under_10k, 1~2만원대 10k_30k, 3~4만원대 30k_50k, \
5~9만원대 50k_100k, 10만원 이상 over_100k (예: 2만 5천원→10k_30k, 3만원→30k_50k). \
'가성비', '비싸다' 같은 말만으로는 추측하지 않고 null.
"""


class LabelOut(BaseModel):
    is_wine_label: bool = Field(description="사진에 와인 라벨이 보이면 true")
    name: str | None = Field(description="와인 이름, 라벨 원래 표기")
    producer: str | None = Field(description="생산자, 라벨 원래 표기")
    vintage: int | None = Field(description="수확 연도 4자리, 없으면 null")
    country: str | None = Field(description="생산 국가, 한국어")
    region: str | None = Field(description="생산 지역, 한국어")
    grapes: list[str] = Field(description="품종, 한국어")
    type: Literal["red", "white", "rose", "sparkling", "dessert", "fortified"] | None
    abv: float | None = Field(description="알코올 도수(%)")


class TasteOut(BaseModel):
    sweetness: int | None = Field(description="당도 1~5")
    acidity: int | None = Field(description="산도 1~5")
    tannin: int | None = Field(description="타닌 1~5")
    body: int | None = Field(description="바디 1~5")
    finish: int | None = Field(description="여운 1~5")
    aromas: list[str] = Field(description="향·맛 태그, 한국어 명사")
    food_pairing: str | None
    summary: str | None = Field(description="한 줄 총평, 40자 이내")
    rating_hint: float | None = Field(description="사용자가 말한 별점, 0.5 단위")
    repurchase_hint: Literal["yes", "maybe", "no"] | None
    price_band_hint: Literal["under_10k", "10k_30k", "30k_50k", "50k_100k", "over_100k"] | None = Field(description="사용자가 말한 가격의 가격대")


ORDER_INSTRUCTIONS = """\
너는 온라인 쇼핑몰의 주문내역 글에서 산 와인을 정리하는 도우미다. 붙여넣은 글은 사이트마다 모양이 다르다.
개인정보는 이미 지워져 있다(가려진 곳은 [이름], [전화번호] 같은 표시). 가려진 내용은 추측하지 않는다.

규칙
- 주문한 상품을 한 줄씩 items에 넣는다. 같은 상품이 여러 번 나오면(상품 목록과 결제 요약 등) 한 번만.
- is_wine: 와인(스파클링·샴페인·포트·셰리 포함)이면 true. 잔, 오프너, 디캔터, 선물 상자, 쇼핑백, 안주, 배송비, 할인, 포인트, 쿠폰은 false.
- name: 와인 이름. 용량(750ml), 수량, 'x 3병 세트', '[무료배송]'·'특가' 같은 판매 문구, '레드와인'·'화이트와인'·'칠레 와인' 같은 일반 설명, 빈티지 숫자는 뺀다. 원래 표기(영어면 영어, 한국어면 한국어)를 따른다.
- producer: 생산자(와이너리)가 상품명에 보이면. 확실하지 않으면 null.
- vintage: 수확 연도 4자리가 상품명에 있으면. NV이거나 없으면 null.
- quantity: 주문 수량(병). 모르면 1.
- unit_price_krw: 한 병 가격(원, 정수). 합계만 있고 수량이 2 이상이면 나눈다. 할인 뒤 실제 낸 가격이 보이면 그 값. 모르면 null.
- type: red, white, rose, sparkling, dessert, fortified 중 상품명으로 확실할 때만. 아니면 null.
- country: 상품명이나 설명에 생산 국가가 보이면 한국어로. 아니면 null.
- shop: 쇼핑몰·매장 이름이 보이면. 없으면 와인을 판 판매자(스토어) 이름. ordered_on: 주문일(YYYY-MM-DD)이 보이면. 없으면 null.
- 글에 없는 값은 지어내지 않는다.
"""


class OrderItemOut(BaseModel):
    name: str = Field(description="와인 이름 (판매 문구·용량·빈티지 제외)")
    producer: str | None = Field(description="생산자")
    vintage: int | None = Field(description="수확 연도 4자리")
    quantity: int = Field(description="주문 수량(병)")
    unit_price_krw: int | None = Field(description="한 병 가격(원)")
    is_wine: bool = Field(description="와인이면 true")
    type: Literal["red", "white", "rose", "sparkling", "dessert", "fortified"] | None
    country: str | None = Field(description="생산 국가, 한국어")


class OrderOut(BaseModel):
    shop: str | None = Field(description="쇼핑몰·매장 이름")
    ordered_on: str | None = Field(description="주문일 YYYY-MM-DD")
    items: list[OrderItemOut]


INSIGHT_INSTRUCTIONS = """너는 사용자의 와인 기록을 보고 취향을 정리해 주고 다음에 살 와인을 추천하는 친절한 소믈리에다.
기록은 와인마다 한 줄로 정리되어 있다: 와인 정보 | 기록 수와 별점 | 평균 맛 수치(1~5) | 향 태그 | 재구매 의향 | 가격대.
메모 원문은 들어 있지 않다. 사용자에 대해 기록에 없는 것은 추측하지 않는다.

규칙
- 모든 말은 기록에 근거한다. 별점이 높은 와인과 낮은 와인을 견주어 차이(종류·품종·산지·맛 수치·향·가격대)를 찾는다.
- 한국어 존댓말 '~해요' 체로 쓴다. 와인 용어는 쉽게 쓴다.
- summary: 내 취향 요약 3~4문장. 근거가 되는 숫자를 한두 개 넣는다 (예: "별점 4점 이상 와인 6개 중 5개가 산도 4 이상이에요").
- likes: 좋아하는 특징 2~5개, 각 25자 이내 (예: "산도가 높은 와인", "체리·라즈베리 향").
- dislikes: 덜 좋아하는 특징 0~4개, 각 25자 이내. 근거가 없으면 빈 목록.
- recommendations: 다음에 사 볼 와인 3~5개.
  - title: 스타일·품종·산지 (예: "뉴질랜드 피노 누아", "북부 론 시라").
  - 대부분은 아직 마셔 보지 않은 품종·산지로 하되, 좋아한 와인과 비슷한 것을 하나쯤 넣어도 된다.
  - why: 내 기록과 이어지는 이유, 60자 이내 (예: "별점이 높았던 칠레 카베르네처럼 과일 향이 진하면서 타닌은 더 부드러워요").
  - examples: 한국에서 구하기 쉬운 실제 와인 0~3개, "생산자 와인이름" 형태. 확실하지 않으면 빈 목록. 이미 마신 와인은 넣지 않는다.
  - price_hint: 사용자가 주로 사거나 별점이 좋았던 가격대에 맞춘 가격대 (예: "2~3만원대"). 모르면 null.
- note: 기록이 적거나 한쪽(예: 레드만)으로 치우쳐 분석에 한계가 있으면 한 문장으로 알려 준다. 아니면 null.
"""


class RecommendationOut(BaseModel):
    title: str = Field(description="스타일·품종·산지")
    why: str = Field(description="내 기록과 이어지는 이유, 60자 이내")
    examples: list[str] = Field(description="예시 와인 이름 0~3개")
    price_hint: str | None = Field(description="가격대, 예: 2~3만원대")


class InsightOut(BaseModel):
    summary: str = Field(description="내 취향 요약 3~4문장")
    likes: list[str] = Field(description="좋아하는 특징 2~5개")
    dislikes: list[str] = Field(description="덜 좋아하는 특징 0~4개")
    recommendations: list[RecommendationOut] = Field(description="다음에 살 와인 3~5개")
    note: str | None = Field(description="분석의 한계 한 문장, 없으면 null")


class AIResponseError(RuntimeError):
    pass


def image_to_data_url(path: Path, max_side: int = LABEL_IMAGE_MAX_SIDE) -> str:
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def describe_wine(wine: LabelInfo | None) -> str:
    if wine is None:
        return "모름"
    parts = [wine.producer, wine.name, str(wine.vintage) if wine.vintage else None]
    extra = [wine.country, wine.region, ", ".join(wine.grapes) if wine.grapes else None, wine.type]
    head = " ".join(p for p in parts if p) or "이름 모름"
    tail = " / ".join(p for p in extra if p)
    return f"{head} ({tail})" if tail else head


class OpenAIProvider:
    provider_name = "openai"

    def __init__(self, *, api_key: str, model: str, reasoning_effort: str = "low",
                 timeout: float = 90.0, client: Any = None) -> None:
        self.model_name = model
        self.reasoning_effort = reasoning_effort.strip()
        self.client = client or OpenAI(api_key=api_key, timeout=timeout, max_retries=2)

    def _parse(self, instructions: str, content: list[dict], schema: type[BaseModel]) -> tuple[Any, CallInfo]:
        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "instructions": instructions,
            "input": [{"role": "user", "content": content}],
            "text_format": schema,
            "store": False,  # OpenAI 쪽에 응답을 남기지 않음
        }
        if self.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
        response = self.client.responses.parse(**kwargs)
        usage = getattr(response, "usage", None)
        call = CallInfo(
            provider="openai",
            model=self.model_name,
            input_tokens=getattr(usage, "input_tokens", None),
            output_tokens=getattr(usage, "output_tokens", None),
        )
        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            status = getattr(response, "status", None)
            raise AIResponseError(f"모델이 정해진 형식으로 답하지 않았습니다 (status={status})")
        return parsed, call

    def read_label(self, image_path: Path) -> tuple[LabelInfo, CallInfo]:
        content = [
            {"type": "input_text", "text": "이 와인 라벨 사진에서 정보를 읽어 주세요."},
            {"type": "input_image", "image_url": image_to_data_url(image_path), "detail": "high"},
        ]
        out, call = self._parse(LABEL_INSTRUCTIONS, content, LabelOut)
        if not out.is_wine_label:
            return LabelInfo(), call
        info = LabelInfo(
            name=out.name, producer=out.producer, vintage=out.vintage, country=out.country,
            region=out.region, grapes=list(out.grapes), type=out.type, abv=out.abv,
        )
        return info, call

    def structure(self, transcript: str, wine: LabelInfo | None) -> tuple[TasteProfile, CallInfo]:
        text = f"와인: {describe_wine(wine)}\n\n받아쓴 글:\n{transcript.strip()}"
        out, call = self._parse(STRUCTURE_INSTRUCTIONS, [{"type": "input_text", "text": text}], TasteOut)
        profile = TasteProfile(
            sweetness=out.sweetness, acidity=out.acidity, tannin=out.tannin, body=out.body,
            finish=out.finish, aromas=list(out.aromas), food_pairing=out.food_pairing,
            summary=out.summary, rating_hint=out.rating_hint, repurchase_hint=out.repurchase_hint,
            price_band_hint=out.price_band_hint,
        )
        return profile, call

    def parse_order(self, text: str) -> tuple[OrderParse, CallInfo]:
        """주문내역 글(개인정보를 지운 것) → 쇼핑몰·주문일·상품 목록."""
        out, call = self._parse(ORDER_INSTRUCTIONS, [{"type": "input_text", "text": f"주문내역:\n{text}"}], OrderOut)
        items = [
            OrderItem(
                name=i.name.strip(), producer=(i.producer or "").strip() or None,
                vintage=i.vintage if i.vintage and 1800 <= i.vintage <= 2100 else None,
                quantity=max(1, min(i.quantity or 1, 999)),
                unit_price_krw=i.unit_price_krw if i.unit_price_krw and 0 < i.unit_price_krw <= 100_000_000 else None,
                is_wine=i.is_wine, type=i.type, country=i.country,
            )
            for i in out.items
            if i.name and i.name.strip()
        ]
        return OrderParse(shop=(out.shop or "").strip() or None, ordered_on=_parse_date(out.ordered_on), items=items), call


    def analyze_taste(self, records: str) -> tuple[TasteInsight, CallInfo]:
        """정리된 기록(메모 원문 없음) → 취향 요약·추천."""
        out, call = self._parse(INSIGHT_INSTRUCTIONS, [{"type": "input_text", "text": records}], InsightOut)
        clean = lambda items, limit: [i.strip() for i in items if i and i.strip()][:limit]  # noqa: E731
        insight = TasteInsight(
            summary=out.summary.strip(),
            likes=clean(out.likes, 5),
            dislikes=clean(out.dislikes, 4),
            recommendations=[
                Recommendation(title=r.title.strip(), why=r.why.strip(), examples=clean(r.examples, 3),
                               price_hint=(r.price_hint or "").strip() or None)
                for r in out.recommendations[:5]
                if r.title and r.title.strip()
            ],
            note=(out.note or "").strip() or None,
        )
        return insight, call


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value.strip()) if value else None
    except ValueError:
        return None
