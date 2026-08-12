#!/bin/sh
# Подготовка окружения перед стартом: права на /data, ключ, миграции, справочники.
set -e

: "${DATA_DIR:=/data}"

if [ ! -w "$DATA_DIR" ]; then
  echo "FATAL: $DATA_DIR недоступен на запись — проверьте volume и права" >&2
  exit 1
fi

# FTS5 нужен для поиска по каталогу; без него приложение работает, но поиск деградирует до LIKE
python - <<'PY'
import os, sqlite3
d = os.environ.get("DATA_DIR", "/data")
conn = sqlite3.connect(":memory:")
enabled = conn.execute("select sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]
if not enabled:
    print("WARN: SQLite собран без FTS5 — поиск будет работать через LIKE")
    open(os.path.join(d, ".no_fts5"), "w").close()
PY

# Ключ подписи переживает пересоздание контейнера, иначе разлогинит всех при каждом рестарте
if [ -z "$SECRET_KEY" ]; then
  if [ ! -f "$DATA_DIR/secret.key" ]; then
    python -c "import secrets; print(secrets.token_urlsafe(48))" > "$DATA_DIR/secret.key"
    chmod 600 "$DATA_DIR/secret.key"
    echo "Сгенерирован новый SECRET_KEY в $DATA_DIR/secret.key"
  fi
  SECRET_KEY="$(cat "$DATA_DIR/secret.key")"
  export SECRET_KEY
fi

mkdir -p "$DATA_DIR/cache/http"

echo "Применение миграций…"
alembic upgrade head

echo "Наполнение справочников…"
python -m app.seed

exec "$@"
