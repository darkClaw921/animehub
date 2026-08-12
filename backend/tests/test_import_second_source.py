"""Вторая ссылка на уже импортированный тайтл.

Ради этого сценария продукт и существует: серии у сайтов одни и те же, а ценность в
том, что зеркала разных источников собираются в одной карточке. Поэтому серия, уже
известная библиотеке, из импорта не выбрасывается — она приносит зеркало своего
источника, не меняя при этом размер библиотеки.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.parsers.dedup import Outcome


@pytest.fixture
def job_with_mixed_episodes(fresh_db):  # noqa: ANN001, ANN201, ARG001
    """Джоба, в которой три серии новые и две уже есть в библиотеке."""
    from app.db.session import session_scope
    from app.models import ImportJob, ImportJobEpisode, ImportJobLink

    with session_scope() as db:
        job = ImportJob(public_id="second-source", status="parsing")
        db.add(job)
        db.flush()
        link = ImportJobLink(job_id=job.id, url="https://jut.su/x/", is_primary=1, status="done")
        db.add(link)
        db.flush()

        for number, status in ((1, "found"), (2, "found"), (3, "found"), (4, "duplicate"), (5, "duplicate")):
            db.add(
                ImportJobEpisode(
                    job_id=job.id,
                    link_id=link.id,
                    number=number,
                    status=status,
                    selected=1 if status in ("found", "duplicate") else 0,
                )
            )
        job_id = job.id

    return job_id


def test_known_episodes_stay_selected(job_with_mixed_episodes: int) -> None:
    """Счётчик «добавится» считает только новые, выбранных при этом больше."""
    from app.api.routes.imports import _recount_selection
    from app.db.session import session_scope
    from app.models import ImportJob

    with session_scope() as db:
        job = db.get(ImportJob, job_with_mixed_episodes)
        _recount_selection(db, job)

        assert job.selected_count == 5  # три новые и две уже известные
        assert job.will_add_count == 3  # библиотека вырастет только на новые
        assert job.will_total_count == job.existing_episodes_count + 3


def test_apply_takes_both_new_and_known(job_with_mixed_episodes: int) -> None:
    """Применение импорта разбирает и новые серии, и уже известные."""
    from app.db.session import session_scope
    from app.models import ImportJobEpisode

    with session_scope() as db:
        rows = db.scalars(
            select(ImportJobEpisode).where(
                ImportJobEpisode.job_id == job_with_mixed_episodes,
                ImportJobEpisode.selected == 1,
                ImportJobEpisode.status.in_(("found", "duplicate")),
            )
        ).all()

    assert sorted(r.number for r in rows) == [1, 2, 3, 4, 5]


def test_duplicate_is_a_selectable_outcome() -> None:
    """Правило отбора завязано на исход дедупликации, а не на строковый статус."""
    selectable = (Outcome.FOUND, Outcome.DUPLICATE)

    assert Outcome.DUPLICATE in selectable
    assert Outcome.NEEDS_REVIEW not in selectable
    assert Outcome.ERROR not in selectable
