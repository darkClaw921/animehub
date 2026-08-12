"""Отрезки для пропуска: опенинг, эндинг, повтор, анонс

Тайминги жили тремя колонками у серии и потому вмещали ровно один вариант опенинга.
На деле границы отрезка называют сразу несколько источников — сайт, внешний каталог и
сам зритель, — и каждый измерял их на своём рипе: длина серии у разных озвучек
отличается, а вместе с ней уезжают и границы. Вариант без длины, для которой он верен,
применить вслепую нельзя, поэтому отрезки переезжают в свою таблицу, а колонки уходят.

Revision ID: c4a8e15b7d20
Revises: b7f2c1d4e903
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.db.types

revision: str = "c4a8e15b7d20"
down_revision: str | None = "b7f2c1d4e903"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# сайт, отдавший тайминг, в старой схеме не записывался — но отдают их только эти двое,
# так что при переносе сайт восстанавливается по зеркалам самой серии
TIMING_SITES = "('anilibria', 'yummyanime')"

MOVE_INTRO = f"""
    INSERT INTO episode_skips (
        episode_id, kind, start_sec, end_sec, provider, source_slug,
        ref_duration_sec, created_at, updated_at
    )
    SELECT
        e.id, 'opening', e.intro_start_sec, e.intro_end_sec, 'site',
        COALESCE((
            SELECT s.slug FROM episode_sources es
            JOIN source_sites s ON s.id = es.site_id
            WHERE es.episode_id = e.id AND s.slug IN {TIMING_SITES}
            LIMIT 1
        ), ''),
        COALESCE(e.duration_sec, 0),
        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
    FROM episodes e
    WHERE e.intro_start_sec IS NOT NULL AND e.intro_end_sec IS NOT NULL
"""

# у эндинга конца в старой схеме не было: считаем, что титры идут до конца файла
MOVE_OUTRO = f"""
    INSERT INTO episode_skips (
        episode_id, kind, start_sec, end_sec, provider, source_slug,
        ref_duration_sec, created_at, updated_at
    )
    SELECT
        e.id, 'ending', e.outro_start_sec, e.duration_sec, 'site',
        COALESCE((
            SELECT s.slug FROM episode_sources es
            JOIN source_sites s ON s.id = es.site_id
            WHERE es.episode_id = e.id AND s.slug IN {TIMING_SITES}
            LIMIT 1
        ), ''),
        e.duration_sec,
        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
    FROM episodes e
    WHERE e.outro_start_sec IS NOT NULL AND e.duration_sec IS NOT NULL
"""

BACK_INTRO = """
    UPDATE episodes SET
        intro_start_sec = (
            SELECT k.start_sec FROM episode_skips k
            WHERE k.episode_id = episodes.id AND k.kind = 'opening' LIMIT 1
        ),
        intro_end_sec = (
            SELECT k.end_sec FROM episode_skips k
            WHERE k.episode_id = episodes.id AND k.kind = 'opening' LIMIT 1
        ),
        outro_start_sec = (
            SELECT k.start_sec FROM episode_skips k
            WHERE k.episode_id = episodes.id AND k.kind = 'ending' LIMIT 1
        )
"""


def upgrade() -> None:
    op.create_table(
        "episode_skips",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("episode_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("start_sec", sa.Integer(), nullable=False),
        sa.Column("end_sec", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=10), nullable=False),
        sa.Column("source_slug", sa.String(length=40), nullable=False),
        sa.Column("ref_duration_sec", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", app.db.types.UtcDateTime(), nullable=False),
        sa.Column("updated_at", app.db.types.UtcDateTime(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('opening', 'ending', 'recap', 'preview')", name=op.f("ck_episode_skips_kind")
        ),
        sa.CheckConstraint(
            "provider IN ('site', 'aniskip', 'user')", name=op.f("ck_episode_skips_provider")
        ),
        sa.ForeignKeyConstraint(
            ["episode_id"],
            ["episodes.id"],
            name=op.f("fk_episode_skips_episode_id_episodes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_episode_skips_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_episode_skips")),
        sa.UniqueConstraint(
            "episode_id", "kind", "provider", "source_slug", name="uq_episode_skips_key"
        ),
    )
    with op.batch_alter_table("episode_skips", schema=None) as batch_op:
        batch_op.create_index("ix_episode_skips_episode", ["episode_id"], unique=False)

    op.execute(MOVE_INTRO)
    op.execute(MOVE_OUTRO)

    with op.batch_alter_table("episodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("skips_checked_at", app.db.types.UtcDateTime(), nullable=True))
        batch_op.drop_column("intro_start_sec")
        batch_op.drop_column("intro_end_sec")
        batch_op.drop_column("outro_start_sec")

    with op.batch_alter_table("import_job_episodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("outro_start_sec", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("outro_end_sec", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("import_job_episodes", schema=None) as batch_op:
        batch_op.drop_column("outro_end_sec")
        batch_op.drop_column("outro_start_sec")

    with op.batch_alter_table("episodes", schema=None) as batch_op:
        batch_op.add_column(sa.Column("intro_start_sec", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("intro_end_sec", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("outro_start_sec", sa.Integer(), nullable=True))
        batch_op.drop_column("skips_checked_at")

    # назад помещается только по одному варианту на серию — остальные теряются вместе с таблицей
    op.execute(BACK_INTRO)

    with op.batch_alter_table("episode_skips", schema=None) as batch_op:
        batch_op.drop_index("ix_episode_skips_episode")
    op.drop_table("episode_skips")
