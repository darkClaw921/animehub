"""Собранная статика содержит слой ТВ-режима.

Зачем такой тест в бэкенде. Каталог app/static в репозитории не хранится (он в .gitignore):
его наполняет либо Dockerfile, копируя frontend/dist в образ, либо start.sh --local на месте.
Проверяется поэтому не история, а сам артефакт: собрали фронт не из той ветки, потеряли плагин
px→rem в postcss.config.js, уронили правило из @layer при чистке Tailwind — приложение внешне
продолжит работать, просто на телевизоре снова станет нечитаемым, и заметить это можно только
глазами на самом телевизоре.

Тест пропускается, если статики нет: в чистом клоне и в CI до сборки её и не должно быть.
Статические проверки самих исходников живут отдельно — frontend/scripts/lint-tv.mjs.

Проверяются признаки, каждый из которых отвечает за отдельную часть режима:
масштаб, запас под overscan, кинозал плеера, совместимость фокуса со старыми
браузерами телевизоров и сам скрипт-переключатель плотности.
"""

from __future__ import annotations

from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def _bundled_css() -> str:
    files = sorted((STATIC / "assets").glob("index-*.css"))
    if not files:
        pytest.skip("статика не собрана: нет app/static/assets/index-*.css")
    # берём самый крупный: остальные index-*.css могут быть чанками отдельных страниц
    return max(files, key=lambda p: p.stat().st_size).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("needle", "why"),
    [
        ("[data-density=tv]", "правила ТВ-плотности"),
        ("font-size:24px", "корневой кегль ТВ-режима, от которого масштабируется всё"),
        ("--ah-overscan-y", "запас под overscan телевизора"),
        ("@supports selector(:focus-visible)", "fallback фокуса для старых WebOS и Tizen"),
        ("svg.lucide", "масштабирование иконок, до которых не дотягивается px→rem"),
    ],
)
def test_tv_layer_present(needle: str, why: str) -> None:
    assert needle in _bundled_css(), f"в собранном CSS нет {why}: {needle!r}"


def test_font_sizes_are_scalable() -> None:
    """Кегли выражены в rem, иначе корневой множитель их не тронет.

    В пикселях остаётся только сам корень: 16 на десктопе и 20/24/32 в ТВ-режиме
    под разные панели.
    """
    import re

    css = _bundled_css()
    hard = {m.group(1) for m in re.finditer(r"font-size:(\d+)px", css)}
    assert hard <= {"16", "20", "24", "32"}, f"кегли в пикселях помимо корневых: {sorted(hard)}"


def test_density_switch_is_served() -> None:
    """Скрипт плотности лежит отдельным файлом и подключён до отрисовки.

    Инлайном он быть не может: CSP приложения — script-src 'self' без 'unsafe-inline'
    (app/security/headers.py), встроенный скрипт браузер молча заблокирует.
    """
    script = STATIC / "density.js"
    if not script.exists():
        pytest.skip("статика не собрана: нет app/static/density.js")

    body = script.read_text(encoding="utf-8")
    assert "data-density" in body
    assert "ah_density" in body

    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "density.js" in index, "index.html не подключает переключатель плотности"
    assert "viewport-fit=cover" in index, "нет viewport-fit: env(safe-area-inset-*) не заработает"
