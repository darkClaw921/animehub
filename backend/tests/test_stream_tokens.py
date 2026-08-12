"""Билеты проксирования: подпись, срок, привязка к пользователю и защита пути."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.api.errors import ApiError
from app.db.types import utcnow
from app.stream.tokens import (
    TokenError,
    b64url_encode,
    decode_rel,
    encode_rel,
    issue_ctx_token,
    parse_ctx_token,
    validate_rel,
)

CTX_ID = "0123456789abcdef0123456789abcdef"


def _token(user_id: int = 1, *, minutes: int = 60) -> str:
    return issue_ctx_token(CTX_ID, user_id, utcnow() + timedelta(minutes=minutes))


# --- подпись и срок ----------------------------------------------------------


def test_valid_token_round_trip() -> None:
    claims = parse_ctx_token(_token(42))
    assert claims.ctx_id == CTX_ID
    assert claims.user_id == 42
    assert claims.expires_at > utcnow()


def test_tampered_signature_is_rejected() -> None:
    token = _token()
    head, _, signature = token.partition(".")
    broken = f"{head}.{'A' * len(signature)}"
    with pytest.raises(TokenError) as exc:
        parse_ctx_token(broken)
    assert exc.value.code == "bad_token"


def test_tampered_payload_is_rejected() -> None:
    """Подмена пользователя в payload не проходит: подпись считается по нему же."""
    token = _token(1)
    _head, _, signature = token.partition(".")
    forged_head = b64url_encode(
        b'{"c":"' + CTX_ID.encode() + b'","e":9999999999,"u":2,"v":1}'
    )
    with pytest.raises(TokenError) as exc:
        parse_ctx_token(f"{forged_head}.{signature}")
    assert exc.value.code == "bad_token"


def test_expired_token_has_its_own_code() -> None:
    with pytest.raises(TokenError) as exc:
        parse_ctx_token(_token(minutes=-1))
    # именно по этому коду фронт молча перезапрашивает /stream и возвращает позицию
    assert exc.value.code == "token_expired"


def test_garbage_tokens_are_rejected() -> None:
    for candidate in ("", ".", "abc", "a.b.c", "!!!.???", "a." + "b" * 600):
        with pytest.raises(TokenError):
            parse_ctx_token(candidate)


# --- относительные пути ------------------------------------------------------


def test_relative_path_round_trip() -> None:
    assert decode_rel(encode_rel("seg-001.ts?token=abc")) == "seg-001.ts?token=abc"


@pytest.mark.parametrize(
    "rel",
    [
        "../secret.key",
        "a/../../etc/passwd",
        "%2e%2e/secret.key",
        "/absolute/path.ts",
        "//evil.example.net/seg.ts",
        "seg\r\nHost: evil.example.net",
        "seg\nX-Injected: 1",
        "dir\\seg.ts",
        "seg\x00.ts",
        "",
    ],
)
def test_dangerous_paths_are_rejected(rel: str) -> None:
    with pytest.raises(TokenError) as exc:
        validate_rel(rel)
    assert exc.value.code == "bad_path"


def test_path_length_is_capped() -> None:
    with pytest.raises(TokenError):
        validate_rel("a" * 4096)


def test_non_base64_payload_is_rejected() -> None:
    with pytest.raises(TokenError):
        decode_rel("не-base64!")


# --- связка с записью stream_contexts ---------------------------------------


def _chain(db):
    """Минимальная цепочка тайтл → источник → серия → зеркало (внешние ключи включены)."""
    from sqlalchemy import select

    from app.models import Anime, AnimeSource, Episode, EpisodeSource, SourceSite, User

    site = db.scalars(select(SourceSite).where(SourceSite.slug == "anilibria")).one()
    user = User(username="igor", username_norm="igor", password_hash="x")
    other = User(username="masha", username_norm="masha", password_hash="x")
    anime = Anime(slug="test-title", title_ru="Тестовый тайтл")
    db.add_all([user, other, anime])
    db.flush()

    source = AnimeSource(anime_id=anime.id, site_id=site.id, url="https://anilibria.top/a/1")
    episode = Episode(anime_id=anime.id, number=12)
    db.add_all([source, episode])
    db.flush()

    mirror = EpisodeSource(
        episode_id=episode.id,
        anime_source_id=source.id,
        site_id=site.id,
        page_url="https://anilibria.top/a/1/e/12",
    )
    db.add(mirror)
    db.flush()
    return user, other, mirror


def test_context_binds_to_user_and_path(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import SessionLocal
    from app.stream.context import ContextFactory, build_target, load_context

    with SessionLocal() as db:
        user, other, mirror = _chain(db)
        factory = ContextFactory(
            db=db,
            user_id=user.id,
            episode_source_id=mirror.id,
            hosts={"cdn.example.com"},
            headers={"Referer": "https://anilibria.top/"},
        )
        link = factory.link("https://cdn.example.com/hls/1080/index.m3u8")
        db.commit()

        assert link.rel == "index.m3u8"
        assert link.ctx.origin_base == "https://cdn.example.com/hls/1080/"
        assert link.playlist_url().startswith("/api/v1/stream/")

        # повторный запрос того же каталога переиспользует контекст: строка на сегмент не плодится
        again = factory.link("https://cdn.example.com/hls/1080/seg-1.ts")
        assert again.ctx.id == link.ctx.id

        loaded = load_context(db, link.token, user)
        assert loaded.id == link.ctx.id

        # чужой пользователь до контекста не добирается
        with pytest.raises(ApiError) as exc:
            load_context(db, link.token, other)
        assert exc.value.status_code == 403
        assert exc.value.code == "ctx_forbidden"

        assert (
            build_target(loaded, "seg-1.ts")
            == "https://cdn.example.com/hls/1080/seg-1.ts"
        )

        # хост вне списка не соберётся даже как абсолютная ссылка
        with pytest.raises(ApiError) as exc:
            build_target(loaded, "https://evil.example.net/seg.ts")
        assert exc.value.code in ("path_escape", "host_not_allowed")


def test_revoked_and_expired_contexts_are_refused(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import SessionLocal
    from app.stream.context import ContextFactory, load_context

    with SessionLocal() as db:
        user, _other, mirror = _chain(db)
        factory = ContextFactory(
            db=db,
            user_id=user.id,
            episode_source_id=mirror.id,
            hosts={"cdn.example.com"},
            headers={},
        )
        link = factory.link("https://cdn.example.com/hls/index.m3u8")
        db.commit()

        link.ctx.revoked_at = utcnow()
        db.commit()
        with pytest.raises(ApiError) as exc:
            load_context(db, link.token, user)
        assert exc.value.code == "ctx_revoked"

        link.ctx.revoked_at = None
        link.ctx.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
        with pytest.raises(ApiError) as exc:
            load_context(db, link.token, user)
        assert exc.value.code == "token_expired"
