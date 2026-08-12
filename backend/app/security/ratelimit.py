"""Ограничение частоты запросов.

Счётчики живут в памяти процесса (процесс один), а блокировка аккаунта — в БД,
чтобы переживать рестарт. Отдельной таблицы попыток входа нет: хватает
users.failed_login_count и users.locked_until.
"""

from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Request

from app.core.keys import K_IPSALT
from app.config import settings


@dataclass(frozen=True, slots=True)
class Rule:
    limit: int
    window_sec: int


RULES: dict[str, Rule] = {
    "login_ip": Rule(5, 60),
    "register_ip": Rule(3, 3600),
    "import_user": Rule(10, 3600),
    "import_anon_ip": Rule(3, 3600),
    "stream_ticket": Rule(60, 60),
    "stream_proxy": Rule(300, 60),
    "rescan": Rule(20, 3600),
    # отметка заставки видна всем зрителям, поэтому её частота ограничена как у жалобы
    "skip_mark": Rule(30, 3600),
    "api_ip": Rule(600, 60),
}

# лестница блокировки аккаунта после серии неудачных входов, в минутах
LOCK_LADDER = (1, 2, 5, 15, 60)
LOCK_THRESHOLD = 10

_buckets: dict[str, dict[str, deque[float]]] = defaultdict(lambda: defaultdict(deque))


def client_ip(request: Request) -> str:
    """X-Forwarded-For учитывается только если явно указаны доверенные прокси."""
    if settings.trusted_proxy_list:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def ip_key(ip: str) -> str:
    """IP в счётчиках хранится только хешем."""
    return hashlib.blake2b(ip.encode(), key=K_IPSALT, digest_size=16).hexdigest()


def check(rule_name: str, subject: str) -> int | None:
    """Возвращает Retry-After в секундах, если лимит превышен, иначе None."""
    rule = RULES.get(rule_name)
    if rule is None:
        return None

    now = time.monotonic()
    bucket = _buckets[rule_name][subject]
    cutoff = now - rule.window_sec
    while bucket and bucket[0] < cutoff:
        bucket.popleft()

    if len(bucket) >= rule.limit:
        return max(1, int(bucket[0] + rule.window_sec - now))

    bucket.append(now)
    return None


def reset(rule_name: str, subject: str) -> None:
    _buckets[rule_name].pop(subject, None)


def lock_duration_minutes(failed_count: int) -> int:
    """Сколько минут держать аккаунт закрытым после очередной серии неудач."""
    if failed_count < LOCK_THRESHOLD:
        return 0
    step = min((failed_count - LOCK_THRESHOLD) // 5, len(LOCK_LADDER) - 1)
    return LOCK_LADDER[step]
