"""Защита от SSRF.

Главный принцип: проверяется РЕЗУЛЬТАТ DNS-резолва, а не строка хоста. Это одним махом
закрывает `0177.0.0.1`, `2130706433`, `0x7f000001`, `localtest.me`, `*.nip.io`, `*.sslip.io`
и любые другие способы записать приватный адрес — их не нужно перечислять по одному.

Самый опасный вектор здесь — не видео-прокси, а импорт: URL вводит пользователь.
"""

from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from app.config import settings

MAX_URL_LEN = 4096
ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({80, 443})

BLOCKED_V4 = tuple(
    ipaddress.ip_network(n)
    for n in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.0.2.0/24",
        "192.88.99.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "198.51.100.0/24",
        "203.0.113.0/24",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "255.255.255.255/32",
    )
)

BLOCKED_V6 = tuple(
    ipaddress.ip_network(n)
    for n in (
        "::/128",
        "::1/128",
        "::ffff:0:0/96",
        "64:ff9b::/96",
        "64:ff9b:1::/48",
        "100::/64",
        "2001:db8::/32",
        "2002::/16",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
)

BLOCKED_HOST_EXACT = frozenset(
    {
        "localhost",
        "metadata",
        "metadata.google.internal",
        "instance-data",
        "kubernetes.default",
        "host.docker.internal",
        "gateway.docker.internal",
    }
)

BLOCKED_HOST_SUFFIX = (".local", ".internal", ".localdomain", ".onion", ".arpa", ".home")

DNS_TIMEOUT = 3.0


class BlockedUrl(Exception):
    """URL отвергнут проверками. `code` попадает в ответ API как машиночитаемая причина."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class PinnedTarget:
    """Проверенная цель: список кандидатов-IP + оригинальный хост для Host-заголовка и SNI."""

    url: httpx.URL
    host: str
    port: int
    scheme: str
    ips: list[str] = field(default_factory=list)

    @property
    def ip(self) -> str:
        return self.ips[0]


def _ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # разворачиваем упаковки, которыми маскируют приватные адреса
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _ip_is_public(ip.ipv4_mapped)
        if ip.sixtofour is not None:
            return _ip_is_public(ip.sixtofour)
        if ip.teredo is not None:
            return _ip_is_public(ip.teredo[1])

    networks = BLOCKED_V4 if ip.version == 4 else BLOCKED_V6
    if any(ip in net for net in networks):
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _host_is_blocked(host: str) -> bool:
    h = host.lower().rstrip(".")
    if h in BLOCKED_HOST_EXACT:
        return True
    return h.endswith(BLOCKED_HOST_SUFFIX)


def _normalize_host(host: str) -> str:
    """IDNA-нормализация: юникодные домены приводятся к punycode до всех проверок."""
    h = host.strip().rstrip(".").lower()
    if not h:
        raise BlockedUrl("blocked_host", "Пустое имя хоста")
    if any(c in h for c in "\r\n\t\0 "):
        raise BlockedUrl("blocked_host", "Недопустимые символы в имени хоста")
    if h.startswith("[") and h.endswith("]"):
        return h  # литерал IPv6
    try:
        return h.encode("idna").decode("ascii")
    except UnicodeError:
        # хост-литерал IP или ASCII-строка, которую idna не переваривает — оставляем как есть
        return h


def validate_url_shape(raw: str, *, extra_blocklist: set[str] | None = None) -> httpx.URL:
    """Синтаксические проверки до любого сетевого взаимодействия."""
    if not raw or len(raw) > MAX_URL_LEN:
        raise BlockedUrl("blocked_shape", "Ссылка пустая или слишком длинная")

    raw = raw.strip()
    parts = urlsplit(raw)

    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise BlockedUrl("blocked_scheme", "Поддерживаются только ссылки http и https")
    if parts.username or parts.password or "@" in parts.netloc:
        raise BlockedUrl("blocked_userinfo", "Ссылки с логином и паролем не принимаются")
    if not parts.hostname:
        raise BlockedUrl("blocked_host", "В ссылке не указан домен")

    host = _normalize_host(parts.hostname)
    if _host_is_blocked(host):
        raise BlockedUrl("blocked_host", "Этот домен недоступен для разбора")

    try:
        port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    except ValueError as exc:
        raise BlockedUrl("blocked_port", "Некорректный порт в ссылке") from exc
    if port not in ALLOWED_PORTS:
        raise BlockedUrl("blocked_port", "Разрешены только стандартные порты 80 и 443")

    blocklist = set(settings.static_encoded_blocklist) | set(settings.proxy_denylist)
    if extra_blocklist:
        blocklist |= {d.lower() for d in extra_blocklist}
    if any(host == d or host.endswith("." + d) for d in blocklist):
        raise BlockedUrl("blocked_domain", "Домен добавлен в блоклист")

    allowlist = settings.proxy_allowlist
    if allowlist and not any(host == d or host.endswith("." + d) for d in allowlist):
        raise BlockedUrl("blocked_domain", "Домен не входит в список разрешённых")

    try:
        return httpx.URL(raw).copy_with(host=host, port=parts.port)
    except httpx.InvalidURL as exc:
        # сюда попадают экзотические записи адреса вроде 0177.0.0.1, которые httpx не принимает
        raise BlockedUrl("blocked_host", "Некорректный адрес хоста в ссылке") from exc


def resolve_and_pin(url: httpx.URL) -> PinnedTarget:
    """Резолвит хост и оставляет только публичные адреса.

    Если хоть один ответ DNS указывает в приватную сеть — отказ целиком: смешанный ответ
    это классический приём обхода, когда проверяется лишь первый адрес.
    """
    # raw_host отдаёт punycode: httpx в .host декодирует IDNA обратно в юникод,
    # а резолвить и подставлять в Host нужно именно ASCII-форму
    host = url.raw_host.decode("ascii")
    scheme = url.scheme
    port = url.port or (443 if scheme == "https" else 80)

    literal = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        ip_obj = ipaddress.ip_address(literal)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if not _ip_is_public(ip_obj):
            raise BlockedUrl("blocked_private_ip", "Ссылка ведёт во внутреннюю сеть")
        return PinnedTarget(url=url, host=host, port=port, scheme=scheme, ips=[str(ip_obj)])

    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(DNS_TIMEOUT)
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise BlockedUrl("dns_error", "Домен не найден в DNS") from exc
    finally:
        socket.setdefaulttimeout(old_timeout)

    addresses: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in addresses:
            addresses.append(addr)
    if not addresses:
        raise BlockedUrl("dns_error", "Домен не разрешается в адрес")

    for addr in addresses:
        if not _ip_is_public(ipaddress.ip_address(addr)):
            raise BlockedUrl("blocked_private_ip", "Ссылка ведёт во внутреннюю сеть")

    return PinnedTarget(url=url, host=host, port=port, scheme=scheme, ips=addresses)


def validate_and_pin(raw: str, *, extra_blocklist: set[str] | None = None) -> PinnedTarget:
    return resolve_and_pin(validate_url_shape(raw, extra_blocklist=extra_blocklist))
