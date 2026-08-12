"""Выбор кадра для превью серии.

Главное здесь — не декодирование (им занят ffmpeg), а выбор куска потока: кадр с самого
начала серии почти всегда чёрный или логотип студии, а зашифрованный сегмент декодировать
нечем, и честнее не отдать ничего, чем показать мусор.
"""

from __future__ import annotations

from app.media.preview import _parse_master, _parse_media, pick_segment

BASE = "https://cdn.example.com/title/hls/index.m3u8"

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:RESOLUTION=1280x720,BANDWIDTH=1046000
./720/index.m3u8
#EXT-X-STREAM-INF:RESOLUTION=640x360,BANDWIDTH=464000
./360/index.m3u8
"""

MEDIA = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:10
#EXT-X-PLAYLIST-TYPE:VOD
#EXTINF:10.0,
segment1.ts
#EXTINF:10.0,
segment2.ts
#EXTINF:10.0,
segment3.ts
#EXTINF:10.0,
segment4.ts
#EXTINF:10.0,
segment5.ts
#EXT-X-ENDLIST
"""


def test_master_sorted_by_bandwidth() -> None:
    variants = _parse_master(MASTER, BASE)
    # для кадра берётся самый лёгкий вариант: качество картинки тут вторично
    assert variants[0][1].endswith("/360/index.m3u8")
    assert variants[-1][1].endswith("/720/index.m3u8")


def test_media_segments_absolute() -> None:
    init, segments, encrypted = _parse_media(MEDIA, BASE)
    assert init == ""
    assert not encrypted
    assert len(segments) == 5
    assert segments[0] == (10.0, "https://cdn.example.com/title/hls/segment1.ts")


def test_encrypted_playlist_detected() -> None:
    playlist = MEDIA.replace(
        "#EXT-X-VERSION:3",
        '#EXT-X-VERSION:3\n#EXT-X-KEY:METHOD=AES-128,URI="key.bin"',
    )
    _, _, encrypted = _parse_media(playlist, BASE)
    assert encrypted


def test_key_method_none_is_not_encryption() -> None:
    playlist = MEDIA.replace("#EXT-X-VERSION:3", "#EXT-X-VERSION:3\n#EXT-X-KEY:METHOD=NONE")
    _, _, encrypted = _parse_media(playlist, BASE)
    assert not encrypted


def test_fmp4_init_segment_picked_up() -> None:
    playlist = MEDIA.replace(
        "#EXT-X-VERSION:3", '#EXT-X-VERSION:3\n#EXT-X-MAP:URI="init.mp4"'
    )
    init, _, _ = _parse_media(playlist, BASE)
    assert init == "https://cdn.example.com/title/hls/init.mp4"


def test_frame_taken_after_the_opening_logos() -> None:
    _, segments, _ = _parse_media(MEDIA, BASE)
    # 18% от 50 секунд — девятая секунда, она внутри первого сегмента,
    # но первый сегмент как раз и есть заставка, поэтому берётся следующий
    assert pick_segment(segments).endswith("segment2.ts")


def test_short_playlist_takes_last_segment() -> None:
    _, segments, _ = _parse_media(
        "#EXTM3U\n#EXTINF:5.0,\na.ts\n#EXTINF:5.0,\nb.ts\n", BASE
    )
    assert pick_segment(segments).endswith("b.ts")


def test_empty_playlist_gives_nothing() -> None:
    assert pick_segment([]) == ""
