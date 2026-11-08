"""3단계 M14: 취향 분석 (보내는 글, 저장·목록, 기록이 적을 때, 실패, OpenAI 변환)."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from app.models import AiCall, CellarItem, Tasting, Wine
from app.services import insights as insights_service
from app.services.ai_openai import InsightOut, OpenAIProvider, RecommendationOut
from app.services.insights import build_records
from conftest import new_id

SECRET_NOTE = "엄마 생일에 마심 비밀메모"


def add_wine(client, **fields):
    wid = new_id()
    client.put(f"/api/wines/{wid}", json=fields)
    return wid


def add_tasting(client, **fields):
    tid = new_id()
    client.put(f"/api/tastings/{tid}", json=fields)
    return tid


@pytest.fixture
def five_rated(client):
    montes = add_wine(client, name="Alpha Cabernet Sauvignon", producer="Montes", vintage=2021, type="red",
                      country="칠레", grapes=["카베르네 소비뇽"])
    pinot = add_wine(client, name="Pinot Noir", producer="Test Estate", type="red", country="뉴질랜드", grapes=["피노 누아"])
    ids = [
        add_tasting(client, wine_id=montes, rating=4.0, acidity=4, tannin=4, aromas=["블랙커런트", "오크"],
                    repurchase="yes", price_band="10k_30k", note=SECRET_NOTE, summary="총평 비밀",
                    food_pairing="음식 비밀", tasted_at="2026-09-01T20:00:00+09:00"),
        add_tasting(client, wine_id=montes, rating=3.0, acidity=3, tasted_at="2026-10-01T20:00:00+09:00"),
        add_tasting(client, wine_id=pinot, rating=4.5, acidity=5, aromas=["체리"], tasted_at="2026-10-05T20:00:00+09:00"),
        add_tasting(client, wine_id=pinot, rating=5.0, tasted_at="2026-10-10T20:00:00+09:00"),
    ]
    return {"montes": montes, "pinot": pinot, "tastings": ids}


def test_not_enough_records(client, five_rated):
    add_tasting(client, rating=5.0, note="와인 없는 기록")  # 와인이 없으면 세지 않음
    body = client.get("/api/insights").json()
    assert body == {"items": [], "tastings": 4, "rated": 4, "min_rated": 5, "new_since": 0}
    res = client.post("/api/insights")
    assert res.status_code == 422
    assert "5개 이상" in res.json()["detail"] and "지금 4개" in res.json()["detail"]


def test_run_and_list(client, app, five_rated):
    add_tasting(client, wine_id=five_rated["pinot"], rating=4.0, tasted_at="2026-11-01T20:00:00+09:00")
    res = client.post("/api/insights")
    assert res.status_code == 201
    body = res.json()
    assert body["based_on_count"] == 5 and body["model"] == "fake"
    assert body["content"]["summary"].startswith("산도가 높고")
    assert body["content"]["recommendations"][0] == {
        "title": "뉴질랜드 피노 누아", "why": "산도가 좋고 타닌이 부드러워요",
        "examples": ["Test Estate Pinot Noir"], "price_hint": "3~4만원대",
    }

    # 보낸 글: 와인 정보와 정리된 값만, 메모·총평·음식은 없음
    sent = app.state.providers.taste_analyzer.last_text
    assert "Montes Alpha Cabernet Sauvignon 2021" in sent
    assert "2번, 별점 4/3 (평균 3.5)" in sent
    assert "향: 블랙커런트, 오크" in sent and "또 살래요 1" in sent and "1~2만원대" in sent
    for secret in (SECRET_NOTE, "총평 비밀", "음식 비밀"):
        assert secret not in sent

    listed = client.get("/api/insights").json()
    assert [i["id"] for i in listed["items"]] == [body["id"]]
    assert listed["new_since"] == 0
    # 분석 뒤 새 기록 → 다시 분석하라고 알려 줄 수 있게
    add_tasting(client, wine_id=five_rated["montes"], rating=4.0)
    assert client.get("/api/insights").json()["new_since"] == 1
    second = client.post("/api/insights").json()
    assert [i["id"] for i in client.get("/api/insights").json()["items"]] == [second["id"], body["id"]]

    with Session(app.state.engine) as session:
        calls = session.exec(select(AiCall).where(AiCall.kind == "insight")).all()
        assert len(calls) == 2 and all(c.ok for c in calls)


def test_failure_is_logged(client, app, five_rated):
    add_tasting(client, wine_id=five_rated["pinot"], rating=4.0)

    def boom(records):
        raise RuntimeError("timeout")

    app.state.providers.taste_analyzer.analyze_taste = boom
    res = client.post("/api/insights")
    assert res.status_code == 502
    assert client.get("/api/insights").json()["items"] == []
    with Session(app.state.engine) as session:
        call = session.exec(select(AiCall).where(AiCall.kind == "insight")).one()
        assert call.ok is False and "timeout" in (call.error or "")


def test_no_analyzer(client, app):
    app.state.providers.taste_analyzer = None
    assert client.post("/api/insights").status_code == 503


def test_build_records_prices_and_limit(monkeypatch):
    a = Wine(id=new_id(), name="A", producer="P", type="white", country="프랑스", region="샤블리", grapes=["샤르도네"])
    b = Wine(id=new_id(), name="B", type="red")
    when = lambda d: datetime(2026, 10, d, 11, tzinfo=UTC)  # noqa: E731
    pairs = [
        (Tasting(id=new_id(), wine_id=a.id, rating=4.5, tasted_at=when(1), body=2, finish=4), a),
        (Tasting(id=new_id(), wine_id=b.id, tasted_at=when(5), price_band="30k_50k"), b),
    ]
    cellar = [CellarItem(id=new_id(), wine_id=a.id, price_krw=31_040), CellarItem(id=new_id(), wine_id=a.id, price_krw=33_000)]
    records = build_records(pairs, cellar)
    lines = records.text.splitlines()
    assert lines[0] == "내 와인 기록: 2번, 와인 2가지 (2026-10-01 ~ 2026-10-05)"
    assert lines[2] == "- B / 레드 | 1번, 별점 없음 | 맛 수치 없음 | 향: 없음 | 재구매: 답 없음 | 3~4만원대"  # 최근 것부터
    assert lines[3] == ("- P A / 화이트 / 프랑스 샤블리 / 샤르도네 | 1번, 별점 4.5 | 바디 2 여운 4 | 향: 없음 | 재구매: 답 없음"
                        " | 병당 32,000원")

    monkeypatch.setattr(insights_service, "MAX_WINES", 1)
    limited = build_records(pairs, cellar)
    assert (limited.tastings, limited.wines) == (1, 1) and "- B" in limited.text and "- P A" not in limited.text


def test_openai_analyze_taste_cleans_output():
    out = InsightOut(
        summary=" 산도 높은 레드를 좋아해요. ",
        likes=["높은 산도", " ", "체리 향"],
        dislikes=[],
        recommendations=[
            RecommendationOut(title=" 뉴질랜드 피노 누아 ", why="산도가 좋아요", examples=["A", "B", "C", "D"], price_hint=" "),
            RecommendationOut(title=" ", why="빈 제목은 뺌", examples=[], price_hint=None),
        ],
        note=" ",
    )
    parse = SimpleNamespace(calls=[])

    def fake_parse(**kwargs):
        parse.calls.append(kwargs)
        return SimpleNamespace(output_parsed=out, usage=SimpleNamespace(input_tokens=900, output_tokens=400), status="completed")

    provider = OpenAIProvider(api_key="unused", model="gpt-test", client=SimpleNamespace(responses=SimpleNamespace(parse=fake_parse)))
    insight, call = provider.analyze_taste("내 와인 기록: ...")
    assert parse.calls[0]["text_format"] is InsightOut
    assert parse.calls[0]["input"][0]["content"][0]["text"] == "내 와인 기록: ..."
    assert "메모 원문은 들어 있지 않다" in parse.calls[0]["instructions"]
    assert insight.summary == "산도 높은 레드를 좋아해요."
    assert insight.likes == ["높은 산도", "체리 향"]
    assert [r.title for r in insight.recommendations] == ["뉴질랜드 피노 누아"]
    assert insight.recommendations[0].examples == ["A", "B", "C"] and insight.recommendations[0].price_hint is None
    assert insight.note is None and (call.input_tokens, call.output_tokens) == (900, 400)
