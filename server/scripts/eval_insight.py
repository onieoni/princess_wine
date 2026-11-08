"""취향 분석 점검: 가짜 기록(아래 SAMPLE)을 앱과 같은 방식으로 정리해 AI에 보내고 결과를 보여 준다.
DB에는 아무것도 쓰지 않는다. 맥미니에서 실제 모델로 돌려 품질·비용을 본다 (한 번에 몇 원).

    cd ~/wine-diary/server
    .venv/bin/python scripts/eval_insight.py           # 가짜 기록으로
    .venv/bin/python scripts/eval_insight.py --show    # AI에 보내는 글만 보기 (AI는 부르지 않음)
"""

import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.models import CellarItem, Tasting, Wine  # noqa: E402
from app.services.ai import build_providers  # noqa: E402
from app.services.insights import build_records  # noqa: E402

# (와인, [(별점, 산도, 타닌, 바디, 향, 재구매, 가격대)], 셀러 병당 가격)
SAMPLE = [
    (dict(name="Alpha Cabernet Sauvignon", producer="Montes", vintage=2021, type="red", country="칠레", region="콜차과 밸리",
          grapes=["카베르네 소비뇽"]),
     [(4.0, 3, 4, 4, ["블랙커런트", "오크"], "yes", "10k_30k"), (3.5, 3, 4, 4, ["오크", "바닐라"], "maybe", "10k_30k")], None),
    (dict(name="Bourgogne Pinot Noir", producer="Domaine Test", vintage=2021, type="red", country="프랑스", region="부르고뉴",
          grapes=["피노 누아"]),
     [(4.5, 4, 2, 2, ["체리", "라즈베리", "버섯"], "yes", "30k_50k")], 38_000),
    (dict(name="Chianti Classico", producer="Castello Test", vintage=2020, type="red", country="이탈리아", region="토스카나",
          grapes=["산지오베제"]),
     [(4.5, 5, 3, 3, ["체리", "허브"], "yes", "10k_30k")], 26_000),
    (dict(name="Barossa Shiraz", producer="Test Hill", vintage=2019, type="red", country="호주", region="바로사 밸리",
          grapes=["시라즈"]),
     [(3.0, 2, 4, 5, ["자두", "초콜릿", "오크"], "no", "30k_50k")], None),
    (dict(name="Malbec Reserva", producer="Bodega Test", vintage=2022, type="red", country="아르헨티나", region="멘도사",
          grapes=["말벡"]),
     [(3.0, 2, 3, 5, ["블랙베리", "바닐라"], "no", "10k_30k")], 18_000),
    (dict(name="Chablis", producer="Domaine Test", vintage=2023, type="white", country="프랑스", region="샤블리",
          grapes=["샤르도네"]),
     [(4.5, 5, None, 2, ["레몬", "미네랄"], "yes", "30k_50k"), (4.0, 4, None, 2, ["시트러스", "미네랄"], "yes", "30k_50k")], 42_000),
    (dict(name="Napa Chardonnay", producer="Test Cellars", vintage=2022, type="white", country="미국", region="나파 밸리",
          grapes=["샤르도네"]),
     [(3.0, 2, None, 4, ["버터", "오크", "바닐라"], "no", "50k_100k")], None),
    (dict(name="Marlborough Sauvignon Blanc", producer="Test Bay", vintage=2024, type="white", country="뉴질랜드",
          region="말버러", grapes=["소비뇽 블랑"]),
     [(4.0, 5, None, 2, ["자몽", "풀", "패션프루트"], "yes", "10k_30k")], 21_000),
    (dict(name="Prosecco", producer="Cantina Test", type="sparkling", country="이탈리아", grapes=["글레라"]),
     [(3.5, 3, None, 2, ["사과", "배"], "maybe", "10k_30k")], None),
    (dict(name="Côtes de Provence Rosé", producer="Chateau Test", vintage=2024, type="rose", country="프랑스",
          region="프로방스", grapes=["그르나슈", "생소"]),
     [(4.0, 4, 1, 2, ["딸기", "복숭아"], "yes", "10k_30k")], 19_000),
]


def sample_records():
    start = datetime(2026, 5, 1, 11, tzinfo=UTC)
    pairs, cellar, n = [], [], 0
    for i, (spec, tastings, price) in enumerate(SAMPLE):
        wine = Wine(id=f"w{i}", **spec)
        for rating, acidity, tannin, body, aromas, repurchase, band in tastings:
            n += 1
            t = Tasting(id=f"t{n}", wine_id=wine.id, tasted_at=start + timedelta(days=11 * n), rating=rating,
                        acidity=acidity, tannin=tannin, body=body, aromas=aromas, repurchase=repurchase, price_band=band,
                        note="(메모는 보내지 않음)")
            pairs.append((t, wine))
        if price:
            cellar.append(CellarItem(id=f"c{i}", wine_id=wine.id, price_krw=price))
    return build_records(pairs, cellar)


def main() -> None:
    records = sample_records()
    print(records.text, "\n")
    if "--show" in sys.argv:
        return
    analyzer = build_providers(Settings()).taste_analyzer
    if analyzer is None:
        sys.exit("취향 분석기를 쓸 수 없습니다 (AI_PROVIDER와 키 확인)")
    started = time.monotonic()
    insight, call = analyzer.analyze_taste(records.text)
    print(f"== {analyzer.provider_name}/{analyzer.model_name} · {time.monotonic() - started:.1f}초 · "
          f"토큰 {call.input_tokens}/{call.output_tokens}\n")
    print("요약:", insight.summary)
    print("좋아하는 것:", " / ".join(insight.likes))
    print("덜 좋아하는 것:", " / ".join(insight.dislikes) or "-")
    for r in insight.recommendations:
        print(f"- {r.title} ({r.price_hint or '-'}): {r.why}")
        if r.examples:
            print("    예:", " · ".join(r.examples))
    if insight.note:
        print("참고:", insight.note)


if __name__ == "__main__":
    main()
