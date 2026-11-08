"""사진·녹음 업로드와 파일 처리."""

import io
import shutil

import pytest
from PIL import Image

from conftest import M4A_BYTES, make_jpeg, new_id


def upload_photo(client, tasting_id, data, photo_id=None, kind="label"):
    photo_id = photo_id or new_id()
    return client.put(
        f"/api/photos/{photo_id}",
        data={"tasting_id": tasting_id, "kind": kind},
        files={"file": ("IMG.jpg", data, "image/jpeg")},
    )


def test_photo_is_resized_rotated_and_stripped(client, settings):
    tid = new_id()
    # 3000x2000 사진 + '90도 회전' 방향 정보 + GPS → 2048 이하, 세로로 돌아가고, 메타데이터 없음
    res = upload_photo(client, tid, make_jpeg(3000, 2000, orientation=6, gps=True))
    assert res.status_code == 201
    body = res.json()
    assert (body["width"], body["height"]) == (1365, 2048)

    main = settings.media_path / body["url"].removeprefix("/media/")
    thumb = settings.media_path / body["thumb_url"].removeprefix("/media/")
    with Image.open(main) as img:
        assert img.size == (1365, 2048)
        assert len(img.getexif()) == 0  # GPS 포함 EXIF 전부 제거
    with Image.open(thumb) as img:
        assert max(img.size) == 400


def test_photo_upload_creates_draft_tasting_and_label_job(client):
    tid = new_id()
    upload_photo(client, tid, make_jpeg(800, 600))
    detail = client.get(f"/api/tastings/{tid}").json()
    assert detail["status"] == "draft"
    assert len(detail["photos"]) == 1
    assert [(j["kind"], j["status"]) for j in detail["jobs"]] == [("label", "queued")]
    assert detail["pending_jobs"] == 1


def test_photo_reupload_same_id_is_idempotent(client):
    tid, pid = new_id(), new_id()
    first = upload_photo(client, tid, make_jpeg(800, 600), photo_id=pid)
    again = upload_photo(client, tid, make_jpeg(800, 600), photo_id=pid)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json() == again.json()
    assert len(client.get(f"/api/tastings/{tid}").json()["jobs"]) == 1
    # 같은 사진 ID를 다른 기록에 쓰면 거절
    assert upload_photo(client, new_id(), make_jpeg(800, 600), photo_id=pid).status_code == 409


def test_non_label_photo_has_no_job(client):
    tid = new_id()
    upload_photo(client, tid, make_jpeg(800, 600), kind="other")
    assert client.get(f"/api/tastings/{tid}").json()["jobs"] == []


def test_photo_rejects_non_image_empty_and_too_large(client, settings):
    assert upload_photo(client, new_id(), b"not an image at all").status_code == 415
    assert upload_photo(client, new_id(), b"").status_code == 400
    big = make_jpeg(100, 100) + b"\x00" * settings.max_upload_bytes
    assert upload_photo(client, new_id(), big).status_code == 413


def test_heic_photo_is_converted_to_jpeg(client, settings):
    buf = io.BytesIO()
    try:
        Image.new("RGB", (1200, 900), (10, 20, 30)).save(buf, format="HEIF")
    except (KeyError, OSError, ValueError) as exc:
        pytest.skip(f"이 환경에서는 HEIC로 저장할 수 없음: {exc}")
    res = client.put(
        f"/api/photos/{new_id()}",
        data={"tasting_id": new_id()},
        files={"file": ("IMG.HEIC", buf.getvalue(), "image/heic")},
    )
    assert res.status_code == 201
    with Image.open(settings.media_path / res.json()["url"].removeprefix("/media/")) as img:
        assert img.format == "JPEG"
        assert img.size == (1200, 900)


def upload_voice(client, tasting_id, data, voice_id=None):
    return client.put(
        f"/api/voice/{voice_id or new_id()}",
        data={"tasting_id": tasting_id},
        files={"file": ("rec.m4a", data, "audio/mp4")},
    )


def test_voice_upload_stores_file_and_queues_transcribe(client, settings):
    tid = new_id()
    res = upload_voice(client, tid, M4A_BYTES)
    assert res.status_code == 201
    body = res.json()
    assert body["format"] == "m4a"
    assert (settings.media_path / body["url"].removeprefix("/media/")).read_bytes() == M4A_BYTES
    jobs = client.get(f"/api/tastings/{tid}").json()["jobs"]
    assert [(j["kind"], j["target_id"]) for j in jobs] == [("transcribe", body["id"])]


def test_voice_rejects_unknown_format_and_is_idempotent(client):
    assert upload_voice(client, new_id(), b"plain text, not audio").status_code == 415
    tid, vid = new_id(), new_id()
    assert upload_voice(client, tid, M4A_BYTES, voice_id=vid).status_code == 201
    assert upload_voice(client, tid, M4A_BYTES, voice_id=vid).status_code == 200
    assert upload_voice(client, new_id(), M4A_BYTES, voice_id=vid).status_code == 409


def test_media_serves_only_public_folders(client, settings):
    tid = new_id()
    photo = upload_photo(client, tid, make_jpeg(800, 600)).json()
    res = client.get(photo["thumb_url"])
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    settings.media_path.joinpath("tmp").mkdir(parents=True, exist_ok=True)
    settings.media_path.joinpath("tmp", "x.txt").write_text("x", encoding="utf-8")
    assert client.get("/media/tmp/x.txt").status_code == 404
    assert client.get("/media/..%2Fwine.db").status_code == 404  # 인코딩해서 보내야 클라이언트가 경로를 줄이지 않음
    assert client.get("/media/photos%2F..%2F..%2Fwine.db").status_code == 404
    assert client.get("/media/photos/nope.jpg").status_code == 404


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 없음 (맥미니에서 실행)")
def test_audio_conversion_to_wav_16k(tmp_path):
    import subprocess

    from app.media_probe import probe_duration
    from app.services.audio import to_wav_16k_mono

    source = tmp_path / "tone.m4a"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
         "-ar", "48000", "-c:a", "aac", str(source)],
        check=True,
    )
    wav = tmp_path / "tone.wav"
    to_wav_16k_mono(source, wav)
    assert wav.read_bytes()[:4] == b"RIFF"
    assert abs((probe_duration(wav) or 0) - 2.0) < 0.2
