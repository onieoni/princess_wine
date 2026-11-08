"""AI 품질 점검: 라벨 사진과 녹음으로 모델별 결과·토큰·시간을 비교해 보고서를 만든다 (맥미니에서 실행).

기본 입력은 M1 검증 화면(지금은 지움)으로 보냈던 파일(~/wine-diary-data/m1-test)이다.
다른 사진·녹음으로 점검하려면 --folder로 폴더를 준다.

    cd ~/wine-diary/server
    uv run python scripts/eval_ai.py --since "2026-11-08 13:00" --models gpt-5.4-mini,gpt-5.4

    --price 모델=입력단가,출력단가   (100만 토큰당 USD. 넣으면 예상 비용도 계산)

보고서: ~/wine-diary-data/eval/report-날짜.md (화면에도 출력)
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.services.ai import CallInfo, LabelInfo, TasteProfile, mlx_available  # noqa: E402
from app.services.ai_openai import OpenAIProvider  # noqa: E402

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".webp"}
AUDIO_SUFFIXES = {".mp4", ".m4a", ".webm", ".ogg", ".wav"}


@dataclass
class Outcome:
    value: object | None
    call: CallInfo | None
    seconds: float
    error: str | None = None


def timed(fn) -> Outcome:
    started = time.monotonic()
    try:
        value, call = fn()
        return Outcome(value, call, time.monotonic() - started)
    except Exception as exc:  # 모델별 실패도 보고서에 남긴다
        return Outcome(None, None, time.monotonic() - started, f"{type(exc).__name__}: {exc}"[:200])


def pick_files(folder: Path, suffixes: set[str], since: datetime | None, name_hint: str) -> list[Path]:
    files = [
        p for p in sorted(folder.glob("*"))
        if p.suffix.lower() in suffixes and name_hint in p.name and not p.name.startswith(".")
    ]
    if since:
        files = [p for p in files if datetime.fromtimestamp(p.stat().st_mtime) >= since]
    return files


def cell(value: object) -> str:
    if value is None or value == [] or value == "":
        return "–"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value).replace("|", "/").replace("\n", " ")


def tokens(call: CallInfo | None) -> str:
    if call is None or call.input_tokens is None:
        return "–"
    return f"{call.input_tokens:,} / {call.output_tokens:,}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default="", help="쉼표로 구분 (기본: 설정의 OPENAI_MODEL)")
    parser.add_argument("--since", help="이 시각(YYYY-MM-DD HH:MM) 이후 파일만")
    parser.add_argument("--folder", help="입력 폴더 (기본: DATA_DIR/m1-test)")
    parser.add_argument("--price", action="append", default=[], help="모델=입력,출력 (100만 토큰당 USD)")
    parser.add_argument("--no-voice", action="store_true", help="녹음은 건너뜀")
    args = parser.parse_args()

    settings = Settings()
    key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
    if not key:
        print("OPENAI_API_KEY가 server/.env 에 없습니다.", file=sys.stderr)
        return 1
    models = [m.strip() for m in args.models.split(",") if m.strip()] or [settings.openai_model]
    prices: dict[str, tuple[float, float]] = {}
    for item in args.price:
        model, _, pair = item.partition("=")
        p_in, _, p_out = pair.partition(",")
        prices[model.strip()] = (float(p_in), float(p_out))

    folder = Path(args.folder).expanduser() if args.folder else settings.data_path / "m1-test"
    since = datetime.strptime(args.since, "%Y-%m-%d %H:%M") if args.since else None
    photos = pick_files(folder, PHOTO_SUFFIXES, since, "photo")
    voices = [] if args.no_voice else pick_files(folder, AUDIO_SUFFIXES, since, "audio")
    print(f"사진 {len(photos)}장, 녹음 {len(voices)}개, 모델 {models}", file=sys.stderr)

    providers = {
        m: OpenAIProvider(api_key=key, model=m, reasoning_effort=settings.openai_reasoning_effort,
                          timeout=settings.openai_timeout_seconds)
        for m in models
    }

    # 라벨 인식 (모델별로 4개씩 동시에)
    label_results: dict[tuple[str, str], Outcome] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            (m, p.name): pool.submit(timed, lambda prov=providers[m], path=p: prov.read_label(path))
            for m in models for p in photos
        }
        for k, f in futures.items():
            label_results[k] = f.result()
            print(f"  라벨 {k[0]} {k[1]}: {label_results[k].seconds:.1f}s", file=sys.stderr)

    # 받아쓰기 (한 번) → 맛 평가 정리 (모델별)
    transcripts: dict[str, Outcome] = {}
    taste_results: dict[tuple[str, str], Outcome] = {}
    if voices:
        if not mlx_available():
            print("mlx-whisper를 쓸 수 없어 녹음은 건너뜁니다 (맥미니에서 실행하세요).", file=sys.stderr)
            voices = []
        else:
            from app.services.ai_mlx import MlxTranscriber

            whisper = MlxTranscriber(settings.whisper_model)
            for v in voices:
                transcripts[v.name] = timed(lambda path=v: whisper.transcribe(path))
                print(f"  받아쓰기 {v.name}: {transcripts[v.name].seconds:.1f}s", file=sys.stderr)
            for m in models:
                for v in voices:
                    text = transcripts[v.name].value
                    if isinstance(text, str) and text:
                        taste_results[(m, v.name)] = timed(lambda prov=providers[m], t=text: prov.structure(t, None))

    # 보고서
    lines = [f"# AI 품질 점검 ({datetime.now():%Y-%m-%d %H:%M})", "",
             f"- 모델: {', '.join(models)} (reasoning effort: {settings.openai_reasoning_effort or '없음'})",
             f"- 받아쓰기: {settings.whisper_model}", f"- 사진 {len(photos)}장, 녹음 {len(voices)}개", ""]

    lines += ["## 라벨 인식", "",
              "| 사진 | 모델 | 이름 | 생산자 | 빈티지 | 국가 / 지역 | 품종 | 종류 | 도수 | 토큰(입/출) | 초 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in photos:
        for m in models:
            o = label_results[(m, p.name)]
            if o.error:
                lines.append(f"| {p.name} | {m} | **실패** {cell(o.error)} | | | | | | | – | {o.seconds:.1f} |")
                continue
            info = o.value if isinstance(o.value, LabelInfo) else LabelInfo()
            place = " / ".join(x for x in (info.country, info.region) if x) or None
            lines.append(f"| {p.name} | {m} | {cell(info.name)} | {cell(info.producer)} | {cell(info.vintage)} | "
                         f"{cell(place)} | {cell(info.grapes)} | {cell(info.type)} | {cell(info.abv)} | "
                         f"{tokens(o.call)} | {o.seconds:.1f} |")

    if voices:
        lines += ["", "## 녹음 → 받아쓰기 → 맛 평가 정리"]
        for v in voices:
            t = transcripts[v.name]
            lines += ["", f"### {v.name}", "",
                      f"받아쓰기 ({t.seconds:.1f}초): " + (f"**실패** {t.error}" if t.error else f"> {cell(t.value)}"), "",
                      "| 모델 | 당도 | 산도 | 타닌 | 바디 | 여운 | 향 | 음식 | 총평 | 별점 | 재구매 | 토큰(입/출) | 초 |",
                      "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for m in models:
                o = taste_results.get((m, v.name))
                if o is None:
                    continue
                if o.error:
                    lines.append(f"| {m} | **실패** {cell(o.error)} |" + " |" * 11)
                    continue
                tp = o.value if isinstance(o.value, TasteProfile) else TasteProfile()
                lines.append(f"| {m} | {cell(tp.sweetness)} | {cell(tp.acidity)} | {cell(tp.tannin)} | {cell(tp.body)} | "
                             f"{cell(tp.finish)} | {cell(tp.aromas)} | {cell(tp.food_pairing)} | {cell(tp.summary)} | "
                             f"{cell(tp.rating_hint)} | {cell(tp.repurchase_hint)} | {tokens(o.call)} | {o.seconds:.1f} |")

    lines += ["", "## 모델별 요약 (호출 1회 평균)", "",
              "| 모델 | 작업 | 성공/전체 | 입력 토큰 | 출력 토큰 | 초 | 예상 비용(USD) |", "|---|---|---|---|---|---|---|"]
    for m in models:
        for kind, results in (("라벨 인식", [o for (mm, _), o in label_results.items() if mm == m]),
                              ("맛 평가 정리", [o for (mm, _), o in taste_results.items() if mm == m])):
            if not results:
                continue
            ok = [o for o in results if o.call]
            avg_in = sum(o.call.input_tokens or 0 for o in ok) / len(ok) if ok else 0
            avg_out = sum(o.call.output_tokens or 0 for o in ok) / len(ok) if ok else 0
            avg_s = sum(o.seconds for o in results) / len(results)
            cost = "–"
            if m in prices and ok:
                p_in, p_out = prices[m]
                cost = f"{(avg_in * p_in + avg_out * p_out) / 1_000_000:.5f}"
            lines.append(f"| {m} | {kind} | {len(ok)}/{len(results)} | {avg_in:,.0f} | {avg_out:,.0f} | {avg_s:.1f} | {cost} |")
    if transcripts:
        avg = sum(t.seconds for t in transcripts.values()) / len(transcripts)
        lines.append(f"| {settings.whisper_model} | 받아쓰기 | "
                     f"{sum(1 for t in transcripts.values() if not t.error)}/{len(transcripts)} | – | – | {avg:.1f} | 0 (맥미니) |")

    report = "\n".join(lines) + "\n"
    out_dir = settings.data_path / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"report-{datetime.now():%Y%m%d-%H%M}.md"
    out_file.write_text(report, encoding="utf-8")
    print(report)
    print(f"보고서 저장: {out_file}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
