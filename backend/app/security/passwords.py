"""Пароли: argon2id без «перца».

Перец, выведенный из SECRET_KEY, лежал бы рядом с базой в том же volume — защиты он
не даёт, а его потеря означала бы невосстановимую потерю всех паролей (сброса по почте
у нас нет по условию задачи).
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.config import settings

MIN_LENGTH = 10
MAX_LENGTH = 128
USERNAME_MIN = 3
USERNAME_MAX = 32
USERNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.\-]{2,31}$"

_hasher = PasswordHasher(
    time_cost=settings.argon2_time_cost,
    memory_cost=settings.argon2_memory_kib,
    parallelism=settings.argon2_parallelism,
    hash_len=32,
    salt_len=16,
)

# хеш заведомо несуществующего пароля: сверяемся с ним, когда пользователя нет,
# чтобы время ответа не выдавало существование логина
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalization")

_COMMON_PASSWORDS_FILE = Path(__file__).parent.parent / "data" / "common_passwords.txt"


@lru_cache(maxsize=1)
def _common_passwords() -> frozenset[str]:
    if not _COMMON_PASSWORDS_FILE.is_file():
        return frozenset()
    return frozenset(
        line.strip().lower()
        for line in _COMMON_PASSWORDS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )


class PasswordPolicyError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def normalize_password(raw: str) -> str:
    return unicodedata.normalize("NFKC", raw)


def normalize_username(raw: str) -> str:
    return unicodedata.normalize("NFKC", raw).strip().lower()


def validate_password(raw: str, *, username: str | None = None) -> str:
    pwd = normalize_password(raw)
    if len(pwd) < MIN_LENGTH:
        raise PasswordPolicyError(f"Пароль должен быть не короче {MIN_LENGTH} символов")
    if len(pwd) > MAX_LENGTH:
        raise PasswordPolicyError(f"Пароль должен быть не длиннее {MAX_LENGTH} символов")
    if pwd.lower() in _common_passwords():
        raise PasswordPolicyError("Этот пароль слишком распространён — придумайте другой")
    if username and username.lower() in pwd.lower() and len(username) >= 4:
        raise PasswordPolicyError("Пароль не должен содержать ваш логин")
    return pwd


def hash_password(raw: str) -> str:
    return _hasher.hash(normalize_password(raw))


def verify_password(raw: str, stored_hash: str | None) -> bool:
    """При отсутствии пользователя всё равно выполняет проверку — против тайминг-атак."""
    candidate = normalize_password(raw)
    if not stored_hash:
        try:
            _hasher.verify(_DUMMY_HASH, candidate)
        except (VerifyMismatchError, InvalidHashError):
            pass
        return False
    try:
        _hasher.verify(stored_hash, candidate)
    except (VerifyMismatchError, InvalidHashError):
        return False
    return True


def needs_rehash(stored_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


def policy() -> dict:
    return {
        "username": {
            "min": USERNAME_MIN,
            "max": USERNAME_MAX,
            "pattern": USERNAME_PATTERN,
        },
        "password": {
            "min": MIN_LENGTH,
            "max": MAX_LENGTH,
            "deny_common": bool(_common_passwords()),
        },
        "invite_required": bool(settings.registration_invite_code),
        "registration_enabled": settings.registration_enabled,
    }
