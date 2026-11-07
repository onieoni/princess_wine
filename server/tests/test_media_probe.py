import pytest

from app.media_probe import extension_for, sniff_format


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"\xff\xd8\xff\xe1" + b"\x00" * 8, "jpeg"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 4, "png"),
        (b"RIFF\x00\x00\x00\x00WEBP", "webp"),
        (b"RIFF\x00\x00\x00\x00WAVE", "wav"),
        (b"\x1a\x45\xdf\xa3" + b"\x00" * 8, "webm"),
        (b"OggS" + b"\x00" * 8, "ogg"),
        (b"\x00\x00\x00\x18ftypheic", "heic"),
        (b"\x00\x00\x00\x18ftypmif1", "heic"),
        (b"\x00\x00\x00\x18ftypM4A ", "m4a"),
        (b"\x00\x00\x00\x18ftypisom", "mp4"),
        (b"hello world!", "unknown"),
        (b"", "unknown"),
    ],
)
def test_sniff_format(head, expected):
    assert sniff_format(head) == expected


def test_extension_for_unknown_is_bin():
    assert extension_for("unknown") == ".bin"
    assert extension_for("m4a") == ".m4a"
