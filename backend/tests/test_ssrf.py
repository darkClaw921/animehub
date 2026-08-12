"""Тесты SSRF-защиты. Пишутся до любого сетевого кода и должны быть зелёными всегда."""

from __future__ import annotations

import socket

import pytest

from app.net.ssrf import (
    BlockedUrl,
    resolve_and_pin,
    validate_and_pin,
    validate_url_shape,
)

# --- форма URL: отсекается без единого сетевого запроса ---

BAD_SHAPE = [
    ("file:///etc/passwd", "blocked_scheme"),
    ("ftp://example.com/x", "blocked_scheme"),
    ("gopher://example.com/", "blocked_scheme"),
    ("javascript:alert(1)", "blocked_scheme"),
    ("http://user:pass@example.com/", "blocked_userinfo"),
    ("http://example.com:6379/", "blocked_port"),
    ("http://example.com:22/", "blocked_port"),
    ("http://localhost/", "blocked_host"),
    ("http://metadata.google.internal/", "blocked_host"),
    ("http://kubernetes.default/", "blocked_host"),
    ("http://foo.internal/", "blocked_host"),
    ("http://printer.local/", "blocked_host"),
    ("http://host.docker.internal/", "blocked_host"),
    ("http://", "blocked_host"),
    ("", "blocked_shape"),
    ("http://example.com/" + "a" * 5000, "blocked_shape"),
]


@pytest.mark.parametrize(("raw", "code"), BAD_SHAPE)
def test_shape_rejected(raw: str, code: str) -> None:
    with pytest.raises(BlockedUrl) as exc:
        validate_url_shape(raw)
    assert exc.value.code == code


@pytest.mark.parametrize(
    "raw",
    [
        "https://anilibria.top/anime/releases/release/sousou-no-frieren",
        "http://example.com:80/path?a=1",
        "https://example.com:443/",
        "https://xn--80ak6aa92e.com/",
    ],
)
def test_shape_accepted(raw: str) -> None:
    assert validate_url_shape(raw) is not None


def test_idna_normalization() -> None:
    """Юникодный домен приводится к punycode до проверок, а не после."""
    url = validate_url_shape("https://пример.рф/anime")
    assert url.raw_host.decode("ascii").startswith("xn--")


# --- IP-литералы во всех записях: перехватываются проверкой резолва, а не списком строк ---

PRIVATE_LITERALS = [
    "http://127.0.0.1/",
    "http://127.1/",
    "http://0177.0.0.1/",  # восьмеричная запись
    "http://2130706433/",  # десятичная запись
    "http://0x7f000001/",  # шестнадцатеричная
    "http://10.0.0.5/",
    "http://172.16.0.1/",
    "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/",  # метаданные облака
    "http://100.64.0.1/",
    "http://0.0.0.0/",
    "http://[::1]/",
    "http://[fc00::1]/",
    "http://[fe80::1]/",
    "http://[::ffff:127.0.0.1]/",  # ipv4-mapped
    "http://[2002:7f00:1::]/",  # 6to4 вокруг 127.0.0.1
]


@pytest.mark.parametrize("raw", PRIVATE_LITERALS)
def test_private_literals_blocked(raw: str) -> None:
    with pytest.raises(BlockedUrl) as exc:
        validate_and_pin(raw)
    assert exc.value.code in {"blocked_private_ip", "blocked_host", "blocked_shape"}


def test_public_literal_allowed() -> None:
    target = validate_and_pin("http://93.184.216.34/")
    assert target.ips == ["93.184.216.34"]


# --- результат DNS: проверяется он, а не строка хоста ---


@pytest.fixture
def fake_dns(monkeypatch: pytest.MonkeyPatch):
    def _install(addresses: list[str]) -> None:
        def fake_getaddrinfo(host, port, *args, **kwargs):  # noqa: ANN001, ANN202, ARG001
            out = []
            for addr in addresses:
                family = socket.AF_INET6 if ":" in addr else socket.AF_INET
                sockaddr = (addr, port, 0, 0) if family == socket.AF_INET6 else (addr, port)
                out.append((family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr))
            return out

        monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    return _install


def test_dns_pointing_to_loopback_blocked(fake_dns) -> None:  # noqa: ANN001
    """Домены вида *.nip.io и localtest.me резолвятся в 127.0.0.1 — ловятся здесь."""
    fake_dns(["127.0.0.1"])
    with pytest.raises(BlockedUrl) as exc:
        validate_and_pin("http://127.0.0.1.nip.io/")
    assert exc.value.code == "blocked_private_ip"


def test_mixed_dns_answer_rejected_entirely(fake_dns) -> None:  # noqa: ANN001
    """Смешанный ответ DNS отвергается целиком, а не «берём первый публичный»."""
    fake_dns(["93.184.216.34", "127.0.0.1"])
    with pytest.raises(BlockedUrl) as exc:
        validate_and_pin("http://evil.example/")
    assert exc.value.code == "blocked_private_ip"


def test_all_public_answers_are_kept_as_candidates(fake_dns) -> None:  # noqa: ANN001
    """Все публичные адреса сохраняются: транспорт перебирает их при отказе соединения."""
    fake_dns(["93.184.216.34", "93.184.216.35"])
    target = validate_and_pin("http://example.com/")
    assert target.ips == ["93.184.216.34", "93.184.216.35"]
    assert target.host == "example.com"  # для Host-заголовка и SNI


def test_dns_failure_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a, **_k):  # noqa: ANN002, ANN003, ANN202
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    with pytest.raises(BlockedUrl) as exc:
        validate_and_pin("http://nonexistent.example/")
    assert exc.value.code == "dns_error"


def test_pinned_target_keeps_original_host(fake_dns) -> None:  # noqa: ANN001
    fake_dns(["93.184.216.34"])
    target = resolve_and_pin(validate_url_shape("https://example.com/path"))
    assert target.host == "example.com"
    assert target.scheme == "https"
    assert target.port == 443


# --- блоклист и allowlist доменов ---


def test_extra_blocklist_applied(fake_dns) -> None:  # noqa: ANN001
    fake_dns(["93.184.216.34"])
    with pytest.raises(BlockedUrl) as exc:
        validate_and_pin("https://banned.example/x", extra_blocklist={"banned.example"})
    assert exc.value.code == "blocked_domain"


def test_blocklist_covers_subdomains(fake_dns) -> None:  # noqa: ANN001
    fake_dns(["93.184.216.34"])
    with pytest.raises(BlockedUrl):
        validate_and_pin("https://cdn.banned.example/x", extra_blocklist={"banned.example"})
