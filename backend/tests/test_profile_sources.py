"""Способы, которыми сайты хранят список серий, кроме обычных ссылок в разметке.

Проверено на живых страницах источников: animevost держит список строкой javascript,
anidub — вовсе не на странице тайтла, а внутри своего плеера, а jut.su прячет номер
серии в адресе ссылки, тогда как её подпись — это название всего тайтла.
"""

from __future__ import annotations

import pytest
import yaml
from selectolax.parser import HTMLParser

from app.net.encoding import decode_body
from app.parsers.generic.profile_runner import PROFILES_DIR, ProfileAdapter


def _adapter(name: str) -> ProfileAdapter:
    data = yaml.safe_load((PROFILES_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    return ProfileAdapter(None, data)


# --- animevost: список серий строкой javascript ---

VOST_PAGE = """
<html><head><meta charset="utf-8"></head><body>
  <div class="shortstoryHead"><h1>Красная река / Sora wa Akai Kawa no Hotori [1-6 из 12+]</h1></div>
  <div id="list"></div>
  <script>
    var i = 0;
    var data = {"1 серия":"338031578","2 серия":"568115023","3 серия":"1964939239",};
    $.each(data, function(val, key) { $('#list').append(val); });
  </script>
</body></html>
"""


def test_episodes_from_script_variable() -> None:
    adapter = _adapter("animevost")
    episodes = adapter._episodes_from_script(HTMLParser(VOST_PAGE), "https://animevost.org/t.html")

    assert [e.number for e in episodes] == [1, 2, 3]
    # идентификатор ролика сохраняем: по нему серия узнаётся при повторном разборе
    assert [e.external_key for e in episodes] == ["338031578", "568115023", "1964939239"]
    assert all(e.page_url == "https://animevost.org/t.html" for e in episodes)


def test_script_list_survives_trailing_comma() -> None:
    """Запятая перед закрывающей скобкой — обычное дело для таких объектов."""
    adapter = _adapter("animevost")
    assert len(adapter._episodes_from_script(HTMLParser(VOST_PAGE), "https://animevost.org/")) == 3


def test_title_is_split_and_cleaned() -> None:
    adapter, tree = _adapter("animevost"), HTMLParser(VOST_PAGE)

    # счётчик серий меняется с выходом каждой новой и в названии тайтла ему не место
    assert adapter._select_text(tree, "title") == "Красная река"
    assert adapter._select_text(tree, "title_romaji") == "Sora wa Akai Kawa no Hotori"


# --- anidub: серии перечисляет плеер, а не страница тайтла ---

DUB_TITLE_PAGE = """
<html><body>
  <h1 id="news-title">Волшебник Кунон всё видит</h1>
  <iframe id="playeriframe" src="https://player.example.info/index.php?v=/s8/abc&playlist"></iframe>
</body></html>
"""

DUB_PLAYER_PAGE = """
<html><body><main>
  <div class="tabs-sel series-tab active">
    <span data="s8/abc" class="ourspan current">1 серия</span>
    <span data="s7/def" class="ourspan">2 серия</span>
    <span data="s7/ghi" class="ourspan">3 серия</span>
  </div>
</main></body></html>
"""


@pytest.mark.asyncio
async def test_episodes_come_from_player_page(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = _adapter("anidub")

    async def fake_load(url: str):  # noqa: ANN202
        assert url == "https://player.example.info/index.php?v=/s8/abc&playlist"
        return HTMLParser(DUB_PLAYER_PAGE), url, ""

    monkeypatch.setattr(adapter, "_load", fake_load)
    page = "https://online.anidub.com/12264-volshebnik-kunon.html"
    episodes = await adapter._episodes_from_player(HTMLParser(DUB_TITLE_PAGE), page)

    assert [e.number for e in episodes] == [1, 2, 3]
    # ссылкой серии остаётся страница тайтла: адрес внутри плеера живёт недолго
    assert {e.page_url for e in episodes} == {page}


@pytest.mark.asyncio
async def test_player_absent_gives_no_episodes(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = _adapter("anidub")

    async def fail_load(url: str):  # noqa: ANN202, ARG001
        raise AssertionError("плеера на странице нет — ходить некуда")

    monkeypatch.setattr(adapter, "_load", fail_load)
    assert await adapter._episodes_from_player(HTMLParser("<html></html>"), "https://x.test") == []


# --- jut.su: номер серии живёт в адресе ссылки ---

JUTSU_PAGE = """
<html><body>
  <h1 class="header_video">Смотреть Эта фарфоровая кукла влюбилась все серии и сезоны</h1>
  <a href="/sono-bisque-doll/season-1/episode-1.html" class="short-btn black video the_hildi">
    <i>Эта фарфоровая кукла влюбилась 1 сезон </i>1 серия</a>
  <a href="/sono-bisque-doll/season-2/episode-3.html" class="short-btn black video the_hildi">
    <i>Эта фарфоровая кукла влюбилась 2 сезон </i>3 серия</a>
</body></html>
"""


def test_numbers_and_seasons_read_from_href() -> None:
    adapter = _adapter("jutsu")
    episodes = adapter._episodes(HTMLParser(JUTSU_PAGE), "https://jut.su/sono-bisque-doll/")

    assert [(e.season, e.number) for e in episodes] == [(1, 1), (2, 3)]


def test_title_keeps_only_the_name() -> None:
    """«все серии и сезоны» вычитается целиком, иначе от хвоста остаётся «и сезоны»."""
    adapter = _adapter("jutsu")
    assert (
        adapter._select_text(HTMLParser(JUTSU_PAGE), "title")
        == "Эта фарфоровая кукла влюбилась"
    )


# --- кодировка ---


def test_profile_encoding_is_only_a_fallback() -> None:
    """Сайт переехал на utf-8, а в профиле осталась cp1251 — верить надо сайту."""
    body = "Красная река".encode()

    assert decode_body(body, "text/html; charset=UTF-8", fallback="windows-1251") == "Красная река"
    # молчащему сайту подсказка профиля всё ещё нужна
    assert decode_body("Атака".encode("cp1251"), None, fallback="windows-1251") == "Атака"
