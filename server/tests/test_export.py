"""3단계 M15: 데이터 내보내기 (CSV + 사진 zip)."""

import csv
import io
import zipfile

from app.services.export import file_slug, safe_cell
from conftest import make_jpeg, new_id


def read_zip(res) -> zipfile.ZipFile:
    assert res.status_code == 200 and res.headers["content-type"] == "application/zip"
    return zipfile.ZipFile(io.BytesIO(res.content))


def rows(z: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    raw = z.read(name)
    assert raw.startswith("﻿".encode())  # 엑셀에서 한글이 보이게 BOM
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def put_photo(client, **owner):
    pid = new_id()
    res = client.put(f"/api/photos/{pid}", data=owner, files={"file": ("IMG.jpg", make_jpeg(800, 600), "image/jpeg")})
    assert res.status_code == 201
    return pid


def setup_data(client):
    g7 = new_id()
    client.put(f"/api/wines/{g7}", json={"name": "G7 Merlot", "producer": "Concha y Toro", "vintage": 2022, "type": "red",
                                          "country": "칠레", "grapes": ["메를로"]})
    t1, t2 = new_id(), new_id()
    # 한국 시각 11월 8일 00:30 = UTC 11월 7일 → 날짜는 한국 기준으로
    client.put(f"/api/tastings/{t1}", json={"wine_id": g7, "rating": 4.5, "acidity": 4, "aromas": ["체리", "자두"],
                                            "note": "=1+1 수식 같은 메모", "price_band": "under_10k", "repurchase": "yes",
                                            "status": "complete", "tasted_at": "2026-11-08T00:30:00+09:00"})
    client.put(f"/api/tastings/{t2}", json={"wine_id": g7, "tasted_at": "2026-11-08T20:00:00+09:00"})
    put_photo(client, tasting_id=t1)
    put_photo(client, tasting_id=t2)
    cid = new_id()
    client.put(f"/api/cellar/{cid}", json={"wine_id": g7, "quantity": 2, "price_krw": 9900, "shop": "동네 마트",
                                           "purchased_on": "2026-11-01"})
    put_photo(client, cellar_item_id=cid)
    return {"g7": g7, "t1": t1, "t2": t2, "cid": cid}


def test_export_with_photos(client, settings):
    ids = setup_data(client)
    res = client.get("/api/export.zip", params={"photos": "true", "tz_offset": 540})
    assert "wine-diary-" in res.headers["content-disposition"] and "-photos.zip" in res.headers["content-disposition"]
    z = read_zip(res)
    names = sorted(z.namelist())
    assert names == [
        "cellar.csv",
        "photos/2026-11-08_G7_Merlot.jpg",
        "photos/2026-11-08_G7_Merlot_2.jpg",
        "photos/cellar/2026-11-01_G7_Merlot.jpg",
        "tastings.csv",
        "wines.csv",
    ]
    assert z.getinfo("photos/2026-11-08_G7_Merlot.jpg").compress_type == zipfile.ZIP_STORED

    tastings = rows(z, "tastings.csv")
    first = tastings[0]
    assert first["마신 날"] == "2026-11-08 00:30"
    assert (first["와인"], first["생산자"], first["빈티지"], first["종류"], first["국가"]) == ("G7 Merlot", "Concha y Toro", "2022", "레드", "칠레")
    assert (first["별점"], first["산도"], first["향"], first["가격대"], first["재구매"], first["상태"]) == ("4.5", "4", "체리, 자두", "1만원 미만", "또 살래요", "완료")
    assert first["메모"] == "'=1+1 수식 같은 메모"  # 엑셀이 수식으로 실행하지 않게
    assert first["사진"] == "photos/2026-11-08_G7_Merlot.jpg" and first["기록 ID"] == ids["t1"]
    assert tastings[1]["상태"] == "작성 중" and tastings[1]["별점"] == ""

    wines = rows(z, "wines.csv")
    assert (wines[0]["이름"], wines[0]["기록 수"], wines[0]["평균 별점"], wines[0]["셀러 수량"]) == ("G7 Merlot", "2", "4.5", "2")
    assert wines[0]["마지막으로 마신 날"] == "2026-11-08 20:00"

    cellar = rows(z, "cellar.csv")
    assert (cellar[0]["와인"], cellar[0]["수량"], cellar[0]["병당 가격(원)"], cellar[0]["산 곳"], cellar[0]["산 날"]) == (
        "G7 Merlot", "2", "9900", "동네 마트", "2026-11-01")
    assert cellar[0]["넣은 방법"] == "직접 입력" and cellar[0]["사진"] == "photos/cellar/2026-11-01_G7_Merlot.jpg"

    # 임시 파일은 보내고 나면 지운다
    assert list((settings.data_path / "tmp").glob("export-*.zip")) == []


def test_export_csv_only_and_utc(client):
    setup_data(client)
    z = read_zip(client.get("/api/export.zip", params={"tz_offset": 0}))
    assert sorted(z.namelist()) == ["cellar.csv", "tastings.csv", "wines.csv"]
    first = rows(z, "tastings.csv")[0]
    assert first["마신 날"] == "2026-11-07 15:30" and first["사진"] == ""


def test_missing_photo_file_is_skipped(client, settings):
    setup_data(client)
    for path in (settings.media_path / "photos").rglob("*.jpg"):
        path.unlink()
        break
    z = read_zip(client.get("/api/export.zip", params={"photos": "true"}))
    assert len([n for n in z.namelist() if n.startswith("photos/")]) == 2
    # 파일이 없는 사진은 CSV에도 적지 않는다 (지운 것이 기록 사진이든 셀러 사진이든)
    listed = [r["사진"] for r in rows(z, "tastings.csv")] + [r["사진"] for r in rows(z, "cellar.csv")]
    assert len(listed) == 3 and listed.count("") == 1
    assert {n for n in listed if n} == {n for n in z.namelist() if n.startswith("photos/")}


def test_info(client):
    assert client.get("/api/export/info").json() == {"tastings": 0, "wines": 0, "cellar": 0, "photos": 0, "photo_bytes": 0}
    setup_data(client)
    info = client.get("/api/export/info").json()
    assert (info["tastings"], info["wines"], info["cellar"], info["photos"]) == (2, 1, 1, 3)
    assert info["photo_bytes"] > 0


def test_cells_and_slugs():
    assert safe_cell(None) == "" and safe_cell(4.0) == "4" and safe_cell(4.5) == "4.5" and safe_cell(13.5) == "13.5"
    assert safe_cell("+82") == "'+82" and safe_cell("@x") == "'@x" and safe_cell("-") == "-" and safe_cell("메모") == "메모"
    assert file_slug("Château Margaux / 2015: \"Grand\"") == "Château_Margaux_2015_Grand"
    assert file_slug(None) == "wine" and file_slug("   ") == "wine"
    assert len(file_slug("가" * 100)) == 40
