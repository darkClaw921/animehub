"""Переписывание HLS-плейлистов: теги, чужие хосты, DRM и вложенность."""

from __future__ import annotations

import pytest

from app.stream.hls import PlaylistError, is_drm_key, parse_attributes, rewrite_playlist

BASE = "https://cdn.example.com/hls/ru/1080/index.m3u8"
HOSTS = {"cdn.example.com", "keys.example.com"}


def _link(url: str, kind: str) -> str:
    """Заглушка фабрики ссылок: возвращает вид ресурса и исходный адрес."""
    return f"/proxy/{kind}?src={url}"


def _rewrite(body: str, *, hosts: set[str] | None = None, base: str = BASE):
    return rewrite_playlist(
        body, base, allowed_hosts=hosts if hosts is not None else HOSTS, link_for=_link
    )


def test_relative_and_absolute_segments_are_rewritten() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            "#EXT-X-VERSION:3",
            "#EXT-X-TARGETDURATION:6",
            "#EXTINF:6.0,",
            "seg-001.ts",
            "#EXTINF:6.0,",
            "/hls/ru/1080/seg-002.ts",
            "#EXTINF:6.0,",
            "https://cdn.example.com/hls/ru/1080/seg-003.ts",
            "#EXT-X-ENDLIST",
        ]
    )
    result = _rewrite(body)

    assert result.segments == 3
    assert result.dropped == 0
    assert result.is_master is False
    assert result.is_live is False
    assert "/proxy/segment?src=https://cdn.example.com/hls/ru/1080/seg-001.ts" in result.text
    assert "/proxy/segment?src=https://cdn.example.com/hls/ru/1080/seg-002.ts" in result.text
    assert "/proxy/segment?src=https://cdn.example.com/hls/ru/1080/seg-003.ts" in result.text
    # исходные адреса не должны остаться отдельными строками
    assert "\nseg-001.ts" not in result.text


def test_master_playlist_variants_go_to_playlist_route() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            '#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"',
            "1080/index.m3u8",
            "#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720",
            "720/index.m3u8",
            "#EXT-X-STREAM-INF:BANDWIDTH=1200000,RESOLUTION=854x480",
            "480/index.m3u8",
        ]
    )
    result = _rewrite(body)

    assert result.is_master is True
    assert result.variants == 3
    assert result.is_live is False  # мастер-плейлист не считается LIVE
    assert result.text.count("/proxy/playlist?src=") == 3
    assert "/proxy/playlist?src=https://cdn.example.com/hls/ru/1080/720/index.m3u8" in result.text


def test_all_uri_tags_are_rewritten() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            '#EXT-X-SESSION-KEY:METHOD=AES-128,URI="https://keys.example.com/session.key"',
            '#EXT-X-KEY:METHOD=AES-128,URI="key.bin",IV=0x00000000000000000000000000000000',
            '#EXT-X-MAP:URI="init.mp4"',
            '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="RU",URI="audio/ru.m3u8"',
            '#EXT-X-I-FRAME-STREAM-INF:BANDWIDTH=100000,URI="iframe.m3u8"',
            '#EXT-X-PART:DURATION=1.0,URI="part-1.mp4"',
            '#EXT-X-PRELOAD-HINT:TYPE=PART,URI="part-2.mp4"',
            '#EXT-X-RENDITION-REPORT:URI="../720/index.m3u8",LAST-MSN=42',
            "#EXTINF:6.0,",
            "#EXT-X-BYTERANGE:75232@0",
            "seg-001.ts",
        ]
    )
    result = _rewrite(body)

    assert '#EXT-X-SESSION-KEY:METHOD=AES-128,URI="/proxy/key?src=https://keys.example.com/session.key"' in result.text
    assert 'URI="/proxy/key?src=https://cdn.example.com/hls/ru/1080/key.bin"' in result.text
    assert 'URI="/proxy/segment?src=https://cdn.example.com/hls/ru/1080/init.mp4"' in result.text
    assert 'URI="/proxy/playlist?src=https://cdn.example.com/hls/ru/1080/audio/ru.m3u8"' in result.text
    assert 'URI="/proxy/playlist?src=https://cdn.example.com/hls/ru/1080/iframe.m3u8"' in result.text
    assert 'URI="/proxy/segment?src=https://cdn.example.com/hls/ru/1080/part-1.mp4"' in result.text
    assert 'URI="/proxy/segment?src=https://cdn.example.com/hls/ru/1080/part-2.mp4"' in result.text
    assert 'URI="/proxy/playlist?src=https://cdn.example.com/hls/ru/720/index.m3u8"' in result.text
    # EXT-X-BYTERANGE трогать нельзя — это смещение внутри файла, а не ссылка
    assert "#EXT-X-BYTERANGE:75232@0" in result.text
    # остальные атрибуты тега сохраняются
    assert "IV=0x00000000000000000000000000000000" in result.text


def test_foreign_host_segment_is_dropped_with_its_extinf() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            "#EXTINF:6.0,",
            "seg-001.ts",
            "#EXTINF:6.0,",
            "https://evil.example.net/seg-002.ts",
            "#EXTINF:6.0,",
            "seg-003.ts",
            "#EXT-X-ENDLIST",
        ]
    )
    result = _rewrite(body)

    assert result.dropped == 1
    assert result.segments == 2
    assert "evil.example.net" not in result.text
    # осиротевший #EXTINF снят вместе с выброшенной строкой
    assert result.text.count("#EXTINF") == 2


def test_foreign_host_variant_is_dropped_with_stream_inf() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            "#EXT-X-STREAM-INF:BANDWIDTH=5000000",
            "https://evil.example.net/1080/index.m3u8",
            "#EXT-X-STREAM-INF:BANDWIDTH=2500000",
            "720/index.m3u8",
        ]
    )
    result = _rewrite(body)

    assert result.dropped == 1
    assert result.variants == 1
    assert result.text.count("#EXT-X-STREAM-INF") == 1


def test_key_on_foreign_host_makes_playlist_unusable() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            '#EXT-X-KEY:METHOD=AES-128,URI="https://evil.example.net/key.bin"',
            "#EXTINF:6.0,",
            "seg-001.ts",
        ]
    )
    with pytest.raises(PlaylistError) as exc:
        _rewrite(body)
    assert exc.value.code == "key_host_blocked"


def test_widevine_is_detected() -> None:
    body = "\n".join(
        [
            "#EXTM3U",
            "#EXT-X-KEY:METHOD=SAMPLE-AES-CTR,"
            'URI="https://cdn.example.com/wv",'
            'KEYFORMAT="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed",'
            'KEYFORMATVERSIONS="1"',
            "#EXTINF:6.0,",
            "seg-001.ts",
        ]
    )
    with pytest.raises(PlaylistError) as exc:
        _rewrite(body)
    assert exc.value.code == "drm_protected"

    assert is_drm_key({"METHOD": "SAMPLE-AES-CTR"}) is True
    assert is_drm_key({"METHOD": "AES-128", "KEYFORMAT": "identity"}) is False


def test_method_none_key_is_left_alone() -> None:
    body = "\n".join(["#EXTM3U", "#EXT-X-KEY:METHOD=NONE", "#EXTINF:6.0,", "seg-001.ts"])
    result = _rewrite(body)
    assert "#EXT-X-KEY:METHOD=NONE" in result.text


def test_live_playlist_has_no_endlist() -> None:
    body = "\n".join(
        ["#EXTM3U", "#EXT-X-MEDIA-SEQUENCE:120", "#EXTINF:6.0,", "seg-120.ts"]
    )
    result = _rewrite(body)
    assert result.is_live is True

    vod = _rewrite(body + "\n#EXT-X-ENDLIST")
    assert vod.is_live is False


def test_non_http_uri_is_dropped() -> None:
    body = "\n".join(["#EXTM3U", "#EXTINF:6.0,", "data:video/mp2t;base64,AAAA", "#EXT-X-ENDLIST"])
    result = _rewrite(body)
    assert result.dropped == 1
    assert result.segments == 0


def test_limits_are_enforced() -> None:
    with pytest.raises(PlaylistError) as exc:
        _rewrite("#EXTM3U\n" + "\n".join(["#EXTINF:1,"] * 50_001))
    assert exc.value.code == "playlist_too_long"


def test_attribute_parser_keeps_commas_inside_quotes() -> None:
    attrs = parse_attributes('BANDWIDTH=5000000,CODECS="avc1.640028,mp4a.40.2",RESOLUTION=1920x1080')
    assert attrs["CODECS"] == "avc1.640028,mp4a.40.2"
    assert attrs["BANDWIDTH"] == "5000000"
    assert attrs["RESOLUTION"] == "1920x1080"
