"""주문내역 분석 점검: 가짜 주문내역 예시(scripts/samples/orders/*.txt)를 개인정보 지우기 → AI 분석에 넣고 결과를 보여 준다.
DB에는 아무것도 쓰지 않는다. 맥미니에서 실제 모델로 돌려 품질을 본다 (예시 하나에 몇 원).

    cd ~/wine-diary/server
    .venv/bin/python scripts/eval_import.py                  # 예시 전부
    .venv/bin/python scripts/eval_import.py my_order.txt     # 내 주문내역 파일 (개인정보는 지우고)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.services.ai import build_providers  # noqa: E402
from app.services.order_import import redact  # noqa: E402

SAMPLES = Path(__file__).parent / "samples" / "orders"


def main() -> None:
    files = [Path(p) for p in sys.argv[1:]] or sorted(SAMPLES.glob("*.txt"))
    parser = build_providers(Settings()).order_parser
    if parser is None:
        sys.exit("주문내역 분석기를 쓸 수 없습니다 (AI_PROVIDER와 키 확인)")
    print(f"모델: {parser.provider_name}/{parser.model_name}\n")
    for path in files:
        cleaned = redact(path.read_text(encoding="utf-8"))
        parsed, call = parser.parse_order(cleaned.text)
        print(f"== {path.name}  (개인정보 {cleaned.removed}곳 지움, 토큰 {call.input_tokens}/{call.output_tokens})")
        print(f"   쇼핑몰: {parsed.shop} / 주문일: {parsed.ordered_on}")
        for i in parsed.items:
            mark = "와인" if i.is_wine else "제외"
            price = f"{i.unit_price_krw:,}원" if i.unit_price_krw else "-"
            print(f"   [{mark}] {i.name} | {i.producer or '-'} | {i.vintage or 'NV/-'} | {i.quantity}병 | 병당 {price}"
                  f" | {i.type or '-'} | {i.country or '-'}")
        print()


if __name__ == "__main__":
    main()
