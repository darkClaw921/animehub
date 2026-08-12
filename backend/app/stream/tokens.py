"""Подписанные билеты проксирования и безопасное кодирование относительных путей.

Клиент никогда не передаёт нам URL. Он передаёт ctx_token — ссылку на строку
stream_contexts, которую создал сервер после резолва, — и относительный путь
внутри origin_base этого контекста. Абсолютный адрес собирает только сервер.

Токен привязан к пользователю, а не к сессии: ротация сессии при смене пароля
не должна обрывать просмотр на середине серии.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from urllib.parse import unquote

from app.core.keys import K_STREAM

TOKEN_VERSION = 1
MAX_TOKEN_LEN = 512
MAX_REL_LEN = 2048

_B64URL_CHARS = re.compile(r"^[A-Za-z0-9_-]+$")
# символы, которыми пытаются собрать инъекцию в строку запроса к апстриму
_FORBIDDEN_IN_REL = ("\r", "\n", "\\", "\x00", "\t")


class TokenError(Exception):
    """Билет или путь не прошли проверку.

    `code` уезжает клиенту как машинный признак: по token_expired фронт молча
    перезапрашивает /stream и восстанавливает позицию, по остальным — показывает ошибку.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class CtxClaims:
    ctx_id: str
    user_id: int
    expires_at: datetime


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    """Строгий декодер: символы вне алфавита base64url отвергаются, а не игнорируются."""
    if not text or not _B64URL_CHARS.match(text):
        raise TokenError("bad_token", "Некорректная кодировка параметра")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise TokenError("bad_token", "Некорректная кодировка параметра") from exc


def issue_ctx_token(ctx_id: str, user_id: int, expires_at: datetime) -> str:
    """Собирает b64url(payload).b64url(hmac) — подписывается именно закодированный payload."""
    payload = {
        "v": TOKEN_VERSION,
        "c": ctx_id,
        "u": int(user_id),
        "e": int(expires_at.timestamp()),
    }
    head = b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(K_STREAM, head.encode("ascii"), sha256).digest()
    return f"{head}.{b64url_encode(signature)}"


def parse_ctx_token(token: str, *, now: datetime | None = None) -> CtxClaims:
    """Проверяет подпись и срок. Ничего не знает о БД — это делает context.load_context."""
    if not token or len(token) > MAX_TOKEN_LEN or token.count(".") != 1:
        raise TokenError("bad_token", "Некорректный билет воспроизведения")

    head, _, signature = token.partition(".")
    expected = hmac.new(K_STREAM, head.encode("ascii"), sha256).digest()
    if not hmac.compare_digest(b64url_decode(signature), expected):
        raise TokenError("bad_token", "Подпись билета не совпадает")

    try:
        payload = json.loads(b64url_decode(head))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise TokenError("bad_token", "Билет повреждён") from exc

    if not isinstance(payload, dict) or payload.get("v") != TOKEN_VERSION:
        raise TokenError("bad_token", "Неподдерживаемая версия билета")

    ctx_id = payload.get("c")
    user_id = payload.get("u")
    exp = payload.get("e")
    if not isinstance(ctx_id, str) or not ctx_id:
        raise TokenError("bad_token", "Билет без контекста")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise TokenError("bad_token", "Билет без пользователя")
    if not isinstance(exp, int) or isinstance(exp, bool):
        raise TokenError("bad_token", "Билет без срока действия")

    expires_at = datetime.fromtimestamp(exp, tz=timezone.utc)
    if expires_at <= (now or datetime.now(timezone.utc)):
        raise TokenError("token_expired", "Срок билета истёк, запросите поток заново")

    return CtxClaims(ctx_id=ctx_id, user_id=user_id, expires_at=expires_at)


def validate_rel(rel: str) -> None:
    """Относительный путь внутри origin_base: ни выхода вверх, ни абсолютных ссылок."""
    if not rel or len(rel) > MAX_REL_LEN:
        raise TokenError("bad_path", "Недопустимый путь ресурса")
    if rel.startswith("/"):
        raise TokenError("bad_path", "Путь не может быть абсолютным")
    if any(ch in rel for ch in _FORBIDDEN_IN_REL):
        raise TokenError("bad_path", "Недопустимые символы в пути ресурса")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in rel):
        raise TokenError("bad_path", "Управляющие символы в пути ресурса")
    # проверяем и процентное кодирование: апстрим раскроет %2e%2e сам
    if ".." in rel or ".." in unquote(rel):
        raise TokenError("bad_path", "Выход за пределы контекста запрещён")


def encode_rel(rel: str) -> str:
    validate_rel(rel)
    return b64url_encode(rel.encode("utf-8"))


def decode_rel(encoded: str) -> str:
    try:
        rel = b64url_decode(encoded).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TokenError("bad_path", "Путь не является корректным UTF-8") from exc
    validate_rel(rel)
    return rel
