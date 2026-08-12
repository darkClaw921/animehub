"""Отметка о последнем опросе даты выхода следующей серии

Расписание строится из anime.next_episode_at, а дата эта живёт ровно неделю: вышла
серия — и запись протухла. Значит каталог надо переспрашивать, но переспрашивать
всех подряд на каждом прогоне нельзя. Отметка разводит выходящие тайтлы и давно
завершённые по разной частоте опроса.

Revision ID: d5e19c73f4a1
Revises: c4a8e15b7d20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.db.types

revision: str = "d5e19c73f4a1"
down_revision: str | None = "c4a8e15b7d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("anime", sa.Column("airing_checked_at", app.db.types.UtcDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("anime") as batch:
        batch.drop_column("airing_checked_at")
