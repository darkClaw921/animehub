# syntax=docker/dockerfile:1

# --- 1) сборка фронтенда -----------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV NODE_OPTIONS=--max-old-space-size=768
RUN npm run build

# --- 2) зависимости питона в изолированный venv ------------------------------
FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY backend/requirements.txt /src/requirements.txt
RUN pip install --no-cache-dir -r /src/requirements.txt

# --- 3) рантайм --------------------------------------------------------------
FROM python:3.12-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=UTC

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl tini sqlite3 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -u 10001 -m app

# ffmpeg нужен только для превью серий: он вырезает кадр из скачанного нами куска
# потока. В сеть не ходит, данные получает на stdin. Без него превью отключаются сами.
# Берём готовый статический бинарник: пакет из apt тянет за собой звук, X11 и кодеки,
# которых серверу не нужно, и утяжеляет образ вчетверо сильнее.
COPY --from=mwader/static-ffmpeg:7.1 /ffmpeg /usr/local/bin/ffmpeg

COPY --from=deps /opt/venv /opt/venv

WORKDIR /app
COPY backend/ /app/
COPY --from=frontend /fe/dist /app/app/static
COPY docker/entrypoint.sh /entrypoint.sh

RUN chmod +x /entrypoint.sh \
 && mkdir -p /data \
 && chown -R app:app /data /app

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
