"""Разбор amd.online и раскрытие его плеера.

Сайт устроен иначе, чем остальные профили: прямой ссылки на видео в разметке нет,
у каждой серии только адрес встраиваемого плеера, а список серий длиннее вышедшего —
у ещё не вышедших вместо плеера стоит внутренняя ссылка «сообщить о выходе».
"""

from __future__ import annotations

import pytest
import yaml
from selectolax.parser import HTMLParser

from app.models import EpisodeSource
from app.parsers.generic.profile_runner import PROFILES_DIR, ProfileAdapter
from app.resolvers.aser import AserResolver, is_player_url
from app.resolvers.registry import embed_is_supported, mirror_is_playable

PAGE_URL = "https://amd.online/2396-stat-pobeditelem.html"

PAGE = """
<html><head>
<meta property="og:image" content="https://amd.online/uploads/posts/2026-08/poster.webp">
</head><body>
  <h1>Стать победителем </h1>
  <div class="amd-sub-container"><span class="amd-sub">Cheng Ye Xiao He</span></div>
  <div class="amd-meta"><a href="/anime/god/2026/">2026</a><a href="/anime/tip/ona/">ONA</a></div>
  <div class="amd-description">В виртуальном мире фехтовальщик и преступница стали союзниками.</div>
  <section class="buttttons">
    <div class="kontaiher" id="elementb">
      <a data-vid="1" data-vlnk="https://aser.pro/vod/46815"
         href="https://amd.online/2396-stat-pobeditelem/episode/1/seriya-onlayn.html"
         class="BatcoH nav_video_links">1</a>
      <a data-vid="2" data-vlnk="https://aser.pro/vod/46816"
         href="https://amd.online/2396-stat-pobeditelem/episode/2/seriya-onlayn.html"
         class="BatcoH nav_video_links">2</a>
      <a data-vid="3" data-vlnk="/index.php?do=nz&amp;id=2396"
         href="https://amd.online/2396-stat-pobeditelem/episode/3/seriya-onlayn.html"
         class="BatcoH nav_video_links">3</a>
    </div>
  </section>
</body></html>
"""

PLAYER_PAGE = """
<html><body>
<div id="videoplayer46815"></div>
<script>
  var player = new Playerjs({
    id: "videoplayer46815",
    file: "https://aser.pro/content/stream/title/001_46815/hls/index.m3u8"
  });
</script>
</body></html>
"""

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:RESOLUTION=1280x720,BANDWIDTH=1046000
./720/index.m3u8
#EXT-X-STREAM-INF:RESOLUTION=640x360,BANDWIDTH=464000
./360/index.m3u8
"""


@pytest.fixture
def adapter() -> ProfileAdapter:
    data = yaml.safe_load((PROFILES_DIR / "amdonline.yaml").read_text(encoding="utf-8"))
    return ProfileAdapter(None, data)


def test_profile_registered(adapter: ProfileAdapter) -> None:
    assert adapter.slug == "amdonline"
    assert "amd.online" in adapter.domains


def test_title_and_metadata(adapter: ProfileAdapter) -> None:
    tree = HTMLParser(PAGE)
    assert adapter._select_text(tree, "title") == "Стать победителем"
    assert adapter._select_text(tree, "title_romaji") == "Cheng Ye Xiao He"
    assert adapter._select_year(tree) == 2026
    assert adapter._select_text(tree, "poster").endswith("poster.webp")


def test_episodes_take_player_url(adapter: ProfileAdapter) -> None:
    episodes = adapter._episodes(HTMLParser(PAGE), PAGE_URL)

    # третья серия ещё не вышла: вместо плеера у неё внутренняя ссылка сайта
    assert [e.number for e in episodes] == [1, 2]
    assert [e.embed_url for e in episodes] == [
        "https://aser.pro/vod/46815",
        "https://aser.pro/vod/46816",
    ]
    assert episodes[0].page_url.endswith("/episode/1/seriya-onlayn.html")


def test_internal_link_is_not_a_player(adapter: ProfileAdapter) -> None:
    """Относительный адрес на самом сайте потоком считаться не должен."""
    node = HTMLParser('<a data-vlnk="/index.php?do=nz&id=1"></a>').css_first("a")
    assert adapter._embed_url(node, "data-vlnk", PAGE_URL, "amd.online") == ""


# --- плеер ---


def test_player_url_recognised() -> None:
    assert is_player_url("https://aser.pro/vod/46815")
    assert is_player_url("https://www.aser.pro/vod/1")
    assert not is_player_url("https://amd.online/index.php?do=nz")
    assert not is_player_url("")


def test_embed_marks_mirror_playable() -> None:
    """Импорт обязан пометить зеркало играбельным, хотя прямой ссылки ещё нет."""
    assert embed_is_supported("https://aser.pro/vod/46815")
    assert not embed_is_supported("https://amd.online/2396.html")
    assert not embed_is_supported(None)


def test_playable_rule_is_the_same_everywhere() -> None:
    """Импорт и фоновая синхронизация обязаны отвечать одинаково.

    Разойдясь, они дают серию, которая в библиотеке есть, а открыть её нельзя.
    """
    assert mirror_is_playable({}, "https://aser.pro/vod/46978")
    assert mirror_is_playable({"720": "https://cdn.example.com/a.m3u8"}, "")
    assert not mirror_is_playable({}, "https://amd.online/770-serial/episode/236/x.html")
    assert not mirror_is_playable(None, "")


def test_player_file_extracted() -> None:
    assert AserResolver._player_file(PLAYER_PAGE).endswith("/hls/index.m3u8")
    assert AserResolver._player_file("<html>без плеера</html>") == ""


def test_quality_table_single_master() -> None:
    table = AserResolver._quality_table(
        "https://aser.pro/content/stream/title/001/hls/index.m3u8", "https://aser.pro/vod/1"
    )
    # 0 — «качества лежат внутри мастер-плейлиста»
    assert list(table) == [0]


def test_quality_table_labelled() -> None:
    raw = "[720p]https://aser.pro/a/720.m3u8,[360p]https://aser.pro/a/360.m3u8"
    table = AserResolver._quality_table(raw, "https://aser.pro/vod/1")
    assert table == {
        720: "https://aser.pro/a/720.m3u8",
        360: "https://aser.pro/a/360.m3u8",
    }


def test_quality_table_rejects_unsafe() -> None:
    assert AserResolver._quality_table("javascript:alert(1)", "https://aser.pro/vod/1") == {}
    assert AserResolver._quality_table("[720p]file:///etc/passwd", "https://aser.pro/vod/1") == {}


def test_can_handle_only_own_player() -> None:
    resolver = AserResolver()
    assert resolver.can_handle(EpisodeSource(embed_url="https://aser.pro/vod/1"))
    assert not resolver.can_handle(EpisodeSource(embed_url="https://kodik.info/seria/1"))
    assert not resolver.can_handle(EpisodeSource(embed_url=""))
