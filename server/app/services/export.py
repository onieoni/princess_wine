"""데이터 내보내기 (3단계 M15): 기록·와인·셀러 CSV (+ 사진)를 zip 하나로.

- CSV는 엑셀·넘버스에서 한글이 바로 보이게 UTF-8(BOM), 줄바꿈 CRLF, 머리글은 한국어
- 날짜는 폰의 시간대로 (폰이 UTC와의 차이를 분으로 보낸다)
- 사진은 알아볼 수 있는 이름으로: photos/2026-11-08_G7.jpg (같은 이름이면 _2, _3), 셀러 병 사진은 photos/cellar/…
  CSV의 '사진' 칸에 zip 안의 파일 이름을 적어 기록과 사진을 이어 볼 수 있게 한다
- 사진은 이미 압축된 JPEG라 다시 압축하지 않고 넣는다 (빠르고 크기도 비슷)
- 셀에 '=', '+', '@'로 시작하는 글이 있으면 앞에 '를 붙여 엑셀이 수식으로 실행하지 않게 한다
"""

import csv
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlmodel import Session, col, select

from ..models import TASTE_LEVEL_FIELDS, CellarItem, Photo, Tasting, Wine
from ..timeutil import to_utc
from .insights import PRICE_BAND_LABELS, REPURCHASE_LABELS
from .search import TYPE_LABELS

BOM = "﻿"
STATUS_LABELS = {"complete": "완료", "draft": "작성 중"}
SOURCE_LABELS = {"manual": "직접 입력", "photo": "병 사진", "import": "주문내역"}
_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def safe_cell(value: object) -> str:
    """CSV 칸 글자. 엑셀이 수식으로 읽을 글자로 시작하면 앞에 '를 붙인다."""
    if value is None:
        return ""
    if isinstance(value, float):
        text = f"{value:.1f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    else:
        text = str(value)
    return "'" + text if text[:1] in ("=", "+", "@", "\t", "\r") else text


def csv_bytes(header: list[str], rows: list[list[object]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(v) for v in row])
    return (BOM + buf.getvalue()).encode("utf-8")


def file_slug(text: str | None, max_len: int = 40) -> str:
    """파일 이름에 쓸 수 있게: 쓸 수 없는 글자를 빼고 띄어쓰기는 _로."""
    cleaned = _UNSAFE_NAME.sub(" ", text or "").strip()
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    return cleaned[:max_len].rstrip("._") or "wine"


def wine_title(wine: Wine | None) -> str:
    if wine is None:
        return ""
    return wine.name or wine.producer or ""


@dataclass
class ExportSummary:
    tastings: int
    wines: int
    cellar: int
    photos: int  # zip에 넣은 사진 수
    missing_photos: int  # DB에는 있는데 파일이 없는 사진


class _Names:
    """zip 안에서 겹치지 않는 사진 이름."""

    def __init__(self) -> None:
        self.used: Counter[str] = Counter()

    def take(self, folder: str, base: str) -> str:
        self.used[f"{folder}/{base}"] += 1
        n = self.used[f"{folder}/{base}"]
        return f"{folder}/{base}{'' if n == 1 else f'_{n}'}.jpg"


def build_export(session: Session, media_root: Path, out_path: Path, *, include_photos: bool, tz_offset_min: int) -> ExportSummary:
    offset = timedelta(minutes=tz_offset_min)

    def local(dt: datetime | None) -> datetime | None:
        return None if dt is None else (to_utc(dt) + offset).replace(tzinfo=None)

    def local_text(dt: datetime | None) -> str:
        value = local(dt)
        return value.strftime("%Y-%m-%d %H:%M") if value else ""

    def date_text(value: date | None) -> str:
        return value.isoformat() if value else ""

    wines = {w.id: w for w in session.exec(select(Wine)).all()}
    tastings = list(session.exec(select(Tasting).order_by(col(Tasting.tasted_at), col(Tasting.id))).all())
    cellar = list(session.exec(select(CellarItem).order_by(col(CellarItem.created_at), col(CellarItem.id))).all())
    photos = list(session.exec(select(Photo).order_by(col(Photo.created_at), col(Photo.id))).all())

    # 사진 이름 정하기 (기록 순서대로 → 같은 날 같은 와인은 _2, _3)
    names = _Names()
    missing = 0
    photo_files: list[tuple[Photo, str]] = []
    by_tasting: dict[str, list[str]] = {}
    by_cellar: dict[str, list[str]] = {}
    if include_photos:
        tasting_photos: dict[str, list[Photo]] = {}
        cellar_photos: dict[str, list[Photo]] = {}
        for p in photos:
            if p.tasting_id:
                tasting_photos.setdefault(p.tasting_id, []).append(p)
            elif p.cellar_item_id:
                cellar_photos.setdefault(p.cellar_item_id, []).append(p)
        for t in tastings:
            day = local(t.tasted_at).strftime("%Y-%m-%d")  # type: ignore[union-attr]
            for p in tasting_photos.get(t.id, []):
                if not (media_root / p.path).is_file():
                    missing += 1  # DB에는 있는데 파일이 없으면 빼고 CSV에도 적지 않는다
                    continue
                name = names.take("photos", f"{day}_{file_slug(wine_title(wines.get(t.wine_id or '')))}")
                photo_files.append((p, name))
                by_tasting.setdefault(t.id, []).append(name)
        for c in cellar:
            day = (c.purchased_on or local(c.created_at).date()).isoformat()  # type: ignore[union-attr]
            for p in cellar_photos.get(c.id, []):
                if not (media_root / p.path).is_file():
                    missing += 1
                    continue
                name = names.take("photos/cellar", f"{day}_{file_slug(wine_title(wines.get(c.wine_id or '')))}")
                photo_files.append((p, name))
                by_cellar.setdefault(c.id, []).append(name)

    # 기록
    taste_headers = ["당도", "산도", "타닌", "바디", "여운"]
    tasting_rows = []
    for t in tastings:
        w = wines.get(t.wine_id or "")
        tasting_rows.append([
            local_text(t.tasted_at), wine_title(w), w.producer if w else None, w.vintage if w else None,
            TYPE_LABELS.get(w.type or "", "") if w else None, w.country if w else None, w.region if w else None,
            ", ".join(w.grapes or []) if w else None, t.rating,
            *(getattr(t, f) for f in TASTE_LEVEL_FIELDS),
            ", ".join(t.aromas or []), t.food_pairing, t.summary, t.note, t.transcript,
            PRICE_BAND_LABELS.get(t.price_band or "", ""), REPURCHASE_LABELS.get(t.repurchase or "", ""),
            STATUS_LABELS.get(t.status, t.status), " ".join(by_tasting.get(t.id, [])), t.id, t.wine_id,
        ])
    tastings_csv = csv_bytes(
        ["마신 날", "와인", "생산자", "빈티지", "종류", "국가", "산지", "품종", "별점", *taste_headers, "향", "음식", "총평",
         "메모", "받아쓰기", "가격대", "재구매", "상태", "사진", "기록 ID", "와인 ID"],
        tasting_rows,
    )

    # 와인 (기록 수·평균 별점·마지막으로 마신 날·셀러 수량)
    by_wine: dict[str, list[Tasting]] = {}
    for t in tastings:
        if t.wine_id:
            by_wine.setdefault(t.wine_id, []).append(t)
    in_cellar = Counter[str]()
    for c in cellar:
        if c.wine_id:
            in_cellar[c.wine_id] += c.quantity
    wine_rows = []
    for w in sorted(wines.values(), key=lambda w: ((w.name or w.producer or "").lower(), w.vintage or 0, w.id)):
        ts = by_wine.get(w.id, [])
        ratings = [t.rating for t in ts if t.rating is not None]
        wine_rows.append([
            w.name, w.producer, w.vintage, TYPE_LABELS.get(w.type or "", ""), w.country, w.region, ", ".join(w.grapes or []),
            w.abv, len(ts), round(sum(ratings) / len(ratings), 2) if ratings else None,
            local_text(max((t.tasted_at for t in ts), key=to_utc)) if ts else "", in_cellar.get(w.id, 0), w.id,
        ])
    wines_csv = csv_bytes(
        ["이름", "생산자", "빈티지", "종류", "국가", "산지", "품종", "도수", "기록 수", "평균 별점", "마지막으로 마신 날",
         "셀러 수량", "와인 ID"],
        wine_rows,
    )

    # 셀러
    cellar_rows = []
    for c in cellar:
        w = wines.get(c.wine_id or "")
        cellar_rows.append([
            wine_title(w), w.producer if w else None, w.vintage if w else None, c.quantity, c.price_krw, c.shop,
            date_text(c.purchased_on), c.memo, SOURCE_LABELS.get(c.source, c.source), local_text(c.created_at),
            " ".join(by_cellar.get(c.id, [])), c.id, c.wine_id,
        ])
    cellar_csv = csv_bytes(
        ["와인", "생산자", "빈티지", "수량", "병당 가격(원)", "산 곳", "산 날", "메모", "넣은 방법", "넣은 날", "사진",
         "셀러 ID", "와인 ID"],
        cellar_rows,
    )

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("tastings.csv", tastings_csv)
        z.writestr("wines.csv", wines_csv)
        z.writestr("cellar.csv", cellar_csv)
        for photo, name in photo_files:
            z.write(media_root / photo.path, name, compress_type=zipfile.ZIP_STORED)
    return ExportSummary(tastings=len(tastings), wines=len(wines), cellar=len(cellar), photos=len(photo_files),
                         missing_photos=missing)
