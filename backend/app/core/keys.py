"""Производные ключи из SECRET_KEY через HKDF — каждый контур получает свой ключ."""

from __future__ import annotations

import hashlib
import hmac

from app.config import settings


def _hkdf(ikm: bytes, info: bytes, length: int = 32) -> bytes:
    prk = hmac.new(b"animehub-hkdf-salt", ikm, hashlib.sha256).digest()
    okm, block, counter = b"", b"", 1
    while len(okm) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        okm += block
        counter += 1
    return okm[:length]


K_SESSION = _hkdf(settings.secret_bytes, b"session")
K_CSRF = _hkdf(settings.secret_bytes, b"csrf")
K_STREAM = _hkdf(settings.secret_bytes, b"stream")
K_IPSALT = _hkdf(settings.secret_bytes, b"ipsalt")
K_IMG = _hkdf(settings.secret_bytes, b"img")
