"""Транспорт, прибивающий соединение к уже проверенному IP.

Подменяется только адрес подключения: заголовок Host и SNI остаются оригинальными,
поэтому TLS-сертификат проверяется по настоящему имени, а повторного резолва
между проверкой и подключением просто нет — DNS rebinding невозможен.
"""

from __future__ import annotations

import httpx

from app.net.ssrf import PinnedTarget


class PinnedTransport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        target: PinnedTarget | None = request.extensions.get("pinned_target")
        if target is None:
            raise RuntimeError(
                "Запрос без pinned_target: весь исходящий трафик обязан проходить SafeAsyncClient"
            )

        original_host = request.url.host
        last_error: Exception | None = None

        for ip in target.ips:
            connect_host = f"[{ip}]" if ":" in ip else ip
            pinned_request = httpx.Request(
                method=request.method,
                url=request.url.copy_with(host=connect_host),
                headers=request.headers,
                stream=request.stream,
                extensions={
                    **request.extensions,
                    "sni_hostname": original_host,
                },
            )
            # Host обязан остаться оригинальным, иначе виртуальные хосты отдадут не то
            pinned_request.headers["Host"] = (
                original_host
                if target.port in (80, 443)
                else f"{original_host}:{target.port}"
            )
            try:
                return await super().handle_async_request(pinned_request)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                last_error = exc
                continue

        raise last_error or httpx.ConnectError("Не удалось подключиться ни к одному адресу")
