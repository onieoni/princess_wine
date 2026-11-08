"""M12: 주문내역 가져오기 — 개인정보 지우기, AI 분석 미리보기(가짜 AI), 내 와인 매칭, 같은 주문 표시."""

from sqlmodel import Session, func, select

from app.models import AiCall, CellarItem
from app.services.order_import import import_key, redact
from conftest import new_id

ORDER = """[와인몰] 주문 완료 안내
주문번호: 2026110112345
주문일: 2026-11-01
받는분: 김철수
연락처: 010-1234-5678
배송지: 서울특별시 마포구 월드컵로 12길 3, 101호
1. 테스트 와인 2020 750ml  2병  50,000원
2. 와인 오프너  1개  8,000원
결제카드: 신한 1234-****-****-5678
홍길동님 감사합니다. 문의 support@wine.example
배송비 0원 / 총 결제금액 58,000원"""


def test_redact_removes_personal_info_and_keeps_order():
    out = redact(ORDER)
    for secret in ("2026110112345", "김철수", "010-1234-5678", "월드컵로", "1234-****", "홍길동", "support@"):
        assert secret not in out.text
    for kept in ("주문일: 2026-11-01", "테스트 와인 2020 750ml  2병  50,000원", "와인 오프너", "58,000원"):
        assert kept in out.text
    assert out.removed >= 7


def test_redact_masks_inline_numbers_but_not_prices():
    out = redact("문의는 02-123-4567 또는 010 9876 5432\n주민 900101-1234567\n카드 4321 1234 5678 9999\n가격 1,250,000원 30000원")
    assert "[전화번호]" in out.text and "02-123-4567" not in out.text and "9876" not in out.text
    assert "900101" not in out.text and "4321 1234" not in out.text
    assert "1,250,000원 30000원" in out.text


def test_redact_without_colons_and_keeps_wine_names():
    """쌍점 없이 '받는사람 홍길동'처럼 쓰는 쇼핑몰, 그리고 '…로 2022'처럼 주소처럼 보이는 와인 이름."""
    out = redact(
        "주문일자 2026.10.28 | 주문번호 WM20261028-0042\n"
        "받는사람 김가짜 / 010-0000-1111\n휴대폰 010-0000-0000\n배송요청사항: 문 앞에\n"
        "· 까시예로 델 디아블로 메를로 2022 — 3병 — 13,900원\n"
        "픽업자: 이가짜님\n결제수단 신용카드"
    )
    for secret in ("김가짜", "010-0000", "문 앞에", "이가짜", "WM20261028", "신용카드"):
        assert secret not in out.text
    assert "까시예로 델 디아블로 메를로 2022 — 3병 — 13,900원" in out.text
    assert "주문일자 2026.10.28" in out.text


def test_import_key_is_stable():
    from datetime import date

    a = import_key("와인몰", date(2026, 11, 1), "Montes Alpha", 2021, 2, 25000)
    assert a == import_key("와인 몰", date(2026, 11, 1), "montes  alpha", 2021, 2, 25000)  # 띄어쓰기·대소문자 무시
    assert a != import_key("와인몰", date(2026, 11, 1), "Montes Alpha", 2021, 1, 25000)


def test_parse_preview_matches_my_wine_and_sends_redacted_text(client, app):
    wid = new_id()
    client.put(f"/api/wines/{wid}", json={"name": "테스트 와인", "producer": "Fake Winery", "vintage": 2020})
    res = client.post("/api/cellar/import/parse", json={"text": ORDER})
    assert res.status_code == 200
    body = res.json()
    assert (body["shop"], body["ordered_on"]) == ("테스트몰", "2026-11-01")
    assert body["redacted"] >= 7
    wine, opener = body["items"]
    assert (wine["name"], wine["quantity"], wine["price_krw"], wine["is_wine"]) == ("테스트 와인", 2, 25000, True)
    assert wine["match"]["reason"] == "exact" and wine["match"]["wine"]["id"] == wid
    assert opener["is_wine"] is False and opener["match"] is None
    assert wine["already_imported"] is False

    # AI에는 개인정보를 지운 글만 갔다
    sent = app.state.providers.order_parser.last_text
    assert "010-1234-5678" not in sent and "김철수" not in sent and "테스트 와인" in sent
    with Session(app.state.engine) as s:
        assert s.exec(select(func.count()).select_from(AiCall).where(AiCall.kind == "import")).one() == 1
        assert s.exec(select(func.count()).select_from(CellarItem)).one() == 0  # 미리보기는 저장하지 않음


def test_already_imported_after_registering(client):
    first = client.post("/api/cellar/import/parse", json={"text": ORDER}).json()["items"][0]
    cid = new_id()
    res = client.put(f"/api/cellar/{cid}", json={"quantity": first["quantity"], "price_krw": first["price_krw"],
                                                  "source": "import", "import_key": first["import_key"]})
    assert res.status_code == 201
    again = client.post("/api/cellar/import/parse", json={"text": ORDER}).json()["items"][0]
    assert again["already_imported"] is True


def test_parse_validation(client):
    assert client.post("/api/cellar/import/parse", json={"text": ""}).status_code == 422
    assert client.post("/api/cellar/import/parse", json={"text": "연락처: 010-1234-5678"}).status_code == 422  # 지우고 나면 빈 글
    assert client.post("/api/cellar/import/parse", json={}).status_code == 422
