"""Адаптеры сайтов с собственным API в списке допустимых значений

Три сайта — anime365, animelib, yummyanime — разбирались по yaml-профилю, пока их
страницы можно было читать. Теперь одна собирается в браузере, вторая тоже, третья
закрыта формой входа, и данные приходится брать из их собственных API. Каждому нужен
свой адаптер, а список допустимых значений колонки задан ограничением CHECK — в SQLite
оно живёт внутри определения таблицы, поэтому таблица пересоздаётся целиком.

Revision ID: b7f2c1d4e903
Revises: aa33aeb5eb86
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7f2c1d4e903"
down_revision: str | None = "aa33aeb5eb86"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("anilist", "anilibria", "shikimori", "jikan", "profile", "generic")
NEW = (*OLD[:4], "anime365", "animelib", "yummyanime", *OLD[4:])


def _recreate(values: tuple[str, ...]) -> None:
    with op.batch_alter_table("source_sites", schema=None) as batch_op:
        # имя короткое: префикс ck_source_sites_ добавит соглашение об именах
        batch_op.drop_constraint("adapter", type_="check")
        batch_op.create_check_constraint("adapter", sa.text(f"adapter IN {values}"))


def upgrade() -> None:
    _recreate(NEW)


def downgrade() -> None:
    # вернуть сайты на профильный разбор, иначе старое ограничение их не пропустит
    op.execute(
        "UPDATE source_sites SET adapter = 'profile' "
        "WHERE adapter IN ('anime365', 'animelib', 'yummyanime')"
    )
    _recreate(OLD)
