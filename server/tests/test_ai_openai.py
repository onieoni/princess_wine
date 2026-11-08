"""OpenAI 연결부: 보내는 요청의 모양과 응답 변환 (실제 API는 부르지 않는다)."""

import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image

from app.config import DEFAULT_OPENAI_MODEL, Settings
from app.services.ai import LabelInfo, build_providers
from app.services.ai_openai import (
    AIResponseError,
    LabelOut,
    OpenAIProvider,
    TasteOut,
    describe_wine,
    image_to_data_url,
)


class FakeResponses:
    def __init__(self, parsed, usage=(1200, 300), status="completed"):
        self.parsed = parsed
        self.usage = usage
        self.status = status
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            output_parsed=self.parsed,
            usage=SimpleNamespace(input_tokens=self.usage[0], output_tokens=self.usage[1]),
            status=self.status,
        )


def provider_with(parsed, **kwargs):
    responses = FakeResponses(parsed, **kwargs)
    client = SimpleNamespace(responses=responses)
    return OpenAIProvider(api_key="unused", model="gpt-test", client=client), responses


def label_out(**overrides):
    base = dict(is_wine_label=True, name="Margaux", producer="Château Margaux", vintage=2015,
                country="프랑스", region="보르도", grapes=["카베르네 소비뇽", "메를로"], type="red", abv=13.5)
    return LabelOut(**{**base, **overrides})


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "label.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # 90도 회전
    Image.new("RGB", (4000, 3000), (200, 10, 10)).save(path, "JPEG", exif=exif)
    return path


def test_read_label_request_shape(photo):
    provider, responses = provider_with(label_out())
    info, call = provider.read_label(photo)

    sent = responses.calls[0]
    assert sent["model"] == "gpt-test"
    assert sent["store"] is False
    assert sent["reasoning"] == {"effort": "low"}
    assert sent["text_format"] is LabelOut
    content = sent["input"][0]["content"]
    image = next(part for part in content if part["type"] == "input_image")
    assert image["detail"] == "high"
    assert image["image_url"].startswith("data:image/jpeg;base64,")
    with Image.open(io.BytesIO(base64.b64decode(image["image_url"].split(",", 1)[1]))) as sent_img:
        assert max(sent_img.size) == 1536
        assert sent_img.size[1] > sent_img.size[0]  # 방향 정보대로 세로로 돌림

    assert info == LabelInfo(name="Margaux", producer="Château Margaux", vintage=2015, country="프랑스",
                             region="보르도", grapes=["카베르네 소비뇽", "메를로"], type="red", abv=13.5)
    assert (call.provider, call.model, call.input_tokens, call.output_tokens) == ("openai", "gpt-test", 1200, 300)


def test_not_a_label_returns_empty_info(photo):
    provider, _ = provider_with(label_out(is_wine_label=False, name="고양이"))
    info, _ = provider.read_label(photo)
    assert info == LabelInfo()


def test_missing_parsed_output_raises(photo):
    provider, _ = provider_with(None, status="incomplete")
    with pytest.raises(AIResponseError, match="incomplete"):
        provider.read_label(photo)


def test_reasoning_effort_can_be_disabled(photo):
    responses = FakeResponses(label_out())
    provider = OpenAIProvider(api_key="x", model="gpt-4.1", reasoning_effort="",
                              client=SimpleNamespace(responses=responses))
    provider.read_label(photo)
    assert "reasoning" not in responses.calls[0]


def test_structure_sends_transcript_and_wine_context():
    out = TasteOut(sweetness=1, acidity=4, tannin=2, body=None, finish=4, aromas=["체리"],
                   food_pairing="스테이크", summary="산도 좋은 레드", rating_hint=4.5, repurchase_hint="yes",
                   price_band_hint="10k_30k")
    provider, responses = provider_with(out)
    wine = LabelInfo(name="Margaux", producer="Château Margaux", vintage=2015, country="프랑스", grapes=["메를로"])
    profile, _ = provider.structure("  체리 향, 산도가 높아요. 4점 반  ", wine)

    text = responses.calls[0]["input"][0]["content"][0]["text"]
    assert "Château Margaux Margaux 2015" in text
    assert "체리 향, 산도가 높아요. 4점 반" in text
    assert responses.calls[0]["text_format"] is TasteOut
    assert (profile.acidity, profile.body, profile.rating_hint, profile.repurchase_hint) == (4, None, 4.5, "yes")
    assert profile.price_band_hint == "10k_30k"


def test_describe_wine():
    assert describe_wine(None) == "모름"
    assert describe_wine(LabelInfo()) == "이름 모름"
    assert describe_wine(LabelInfo(name="X", type="red")) == "X (red)"


def test_image_to_data_url_keeps_small_images(tmp_path):
    path = tmp_path / "small.jpg"
    Image.new("RGB", (800, 600)).save(path, "JPEG")
    url = image_to_data_url(path)
    with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as img:
        assert img.size == (800, 600)


def test_build_providers_openai(tmp_path):
    base = dict(_env_file=None, data_dir=tmp_path, transcriber="fake")
    no_key = build_providers(Settings(**base, ai_provider="openai"))
    assert no_key.label_reader is None and no_key.structurer is None
    assert any("OPENAI_API_KEY" in p for p in no_key.problems)

    with_key = build_providers(Settings(**base, ai_provider="openai", openai_api_key="sk-test"))
    assert isinstance(with_key.label_reader, OpenAIProvider)
    assert with_key.label_reader is with_key.structurer
    assert with_key.label_reader.model_name == DEFAULT_OPENAI_MODEL


def test_empty_env_values_fall_back_to_defaults(tmp_path):
    env = tmp_path / ".env"
    env.write_text("AI_PROVIDER=openai\nOPENAI_MODEL=\nOPENAI_API_KEY=\nOPENAI_REASONING_EFFORT=\n", encoding="utf-8")
    settings = Settings(_env_file=env)
    assert settings.openai_model == DEFAULT_OPENAI_MODEL
    assert settings.openai_api_key is None
    assert settings.openai_reasoning_effort == "low"


def test_api_key_is_not_exposed(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, openai_api_key="sk-secret-value")
    assert "sk-secret-value" not in repr(settings)
    assert "sk-secret-value" not in str(settings.model_dump())
