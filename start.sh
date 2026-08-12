#!/usr/bin/env bash
# Поднимает AnimeHub целиком: сборка образа, миграции, справочники, запуск.
#
#   ./start.sh              обычный запуск (данные сохраняются)
#   ./start.sh --fresh      с нуля: удалить том с базой и поднять заново
#   ./start.sh --no-build   без пересборки образа
#   ./start.sh --local      без Docker: venv, миграции, сборка фронта, uvicorn
#   ./start.sh --stop       остановить
#   ./start.sh --logs       смотреть логи
#   ./start.sh --status     что сейчас запущено
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

MODE=up
BUILD=1
FRESH=0
LOCAL=0

for arg in "$@"; do
  case "$arg" in
    --fresh)    FRESH=1 ;;
    --no-build) BUILD=0 ;;
    --local)    LOCAL=1 ;;
    --stop)     MODE=stop ;;
    --logs)     MODE=logs ;;
    --status)   MODE=status ;;
    -h|--help)  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Неизвестный аргумент: $arg (см. --help)" >&2; exit 2 ;;
  esac
done

# --- вывод ---------------------------------------------------------------------------
if [ -t 1 ]; then
  B=$'\033[1m'; G=$'\033[32m'; Y=$'\033[33m'; R=$'\033[31m'; D=$'\033[2m'; N=$'\033[0m'
else
  B=""; G=""; Y=""; R=""; D=""; N=""
fi
step() { printf '%s→ %s%s\n' "$B" "$1" "$N"; }
ok()   { printf '  %s✓%s %s\n' "$G" "$N" "$1"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$1"; }
die()  { printf '%s✗ %s%s\n' "$R" "$1" "$N" >&2; exit 1; }

# --- .env ----------------------------------------------------------------------------
ensure_env() {
  if [ ! -f .env ]; then
    [ -f .env.example ] || die "нет ни .env, ни .env.example"
    cp .env.example .env
    ok ".env создан из .env.example"
  fi
  # shellcheck disable=SC2046
  export $(grep -E '^APP_PORT=' .env | xargs) 2>/dev/null || true
  APP_PORT="${APP_PORT:-8080}"
}

# --- ожидание готовности -------------------------------------------------------------
wait_ready() {
  local url="$1" tries="${2:-60}"
  step "Ожидание готовности $url"
  for i in $(seq 1 "$tries"); do
    if curl -fsS "$url/healthz" >/dev/null 2>&1; then
      ok "приложение отвечает (${i}с)"
      return 0
    fi
    sleep 1
  done
  return 1
}

report_ready() {
  local url="$1"
  local body
  body="$(curl -fsS "$url/readyz" 2>/dev/null || true)"
  if [ -z "$body" ]; then
    warn "readyz не ответил"
    return
  fi
  python3 - "$body" <<'PY' 2>/dev/null || echo "  $body"
import json, sys
d = json.loads(sys.argv[1])
c = d.get("checks", {})
print(f"  база данных: {c.get('database')}")
print(f"  источников в справочнике: {c.get('source_sites')}")
print(f"  полнотекстовый поиск: {'есть' if c.get('fts5') else 'нет, поиск через LIKE'}")
PY
}

# =====================================================================================
# Режим без Docker
# =====================================================================================
run_local() {
  command -v python3 >/dev/null || die "не найден python3"
  command -v npm >/dev/null || die "не найден npm"

  ensure_env
  local data_dir="${ROOT}/.local-data"
  mkdir -p "$data_dir"

  export DATA_DIR="$data_dir"
  export DATABASE_URL="sqlite:///${data_dir}/animehub.db"
  export APP_ORIGIN="http://localhost:8000"
  if [ ! -f "$data_dir/secret.key" ]; then
    python3 -c "import secrets; print(secrets.token_urlsafe(48))" > "$data_dir/secret.key"
    chmod 600 "$data_dir/secret.key"
  fi
  SECRET_KEY="$(cat "$data_dir/secret.key")"
  export SECRET_KEY

  step "Зависимости бэкенда"
  if [ ! -d backend/.venv ]; then
    python3 -m venv backend/.venv
    ok "виртуальное окружение создано"
  fi
  backend/.venv/bin/pip install -q --upgrade pip
  backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
  ok "пакеты установлены"

  step "Миграции базы данных"
  (cd backend && .venv/bin/alembic upgrade head 2>&1 | grep -E "Running upgrade|already at" || true)
  ok "схема актуальна"

  step "Справочники источников и жанров"
  (cd backend && .venv/bin/python -m app.seed)

  step "Сборка фронтенда"
  (cd frontend && npm install --silent --no-audit --no-fund && npm run build >/dev/null)
  rm -rf backend/app/static
  cp -r frontend/dist backend/app/static
  ok "статика собрана и разложена"

  step "Запуск"
  echo "  ${D}остановить: Ctrl+C${N}"
  echo
  printf '%sAnimeHub: http://localhost:8000%s\n\n' "$B" "$N"
  exec backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
}

# =====================================================================================
# Docker
# =====================================================================================
require_docker() {
  command -v docker >/dev/null || die "Docker не установлен"

  if docker info >/dev/null 2>&1; then
    return
  fi

  # OrbStack и Docker Desktop умеют стартовать из терминала
  if command -v orb >/dev/null 2>&1; then
    warn "движок Docker не запущен, поднимаю OrbStack"
    orb start >/dev/null 2>&1 || true
  elif [ -d "/Applications/Docker.app" ]; then
    warn "движок Docker не запущен, открываю Docker Desktop"
    open -a Docker >/dev/null 2>&1 || true
  fi

  for _ in $(seq 1 30); do
    docker info >/dev/null 2>&1 && { ok "движок Docker готов"; return; }
    sleep 2
  done
  die "движок Docker не отвечает — запустите его вручную и повторите"
}

compose() { docker compose "$@"; }

case "$MODE" in
  stop)
    require_docker
    step "Остановка"
    compose down
    ok "контейнер остановлен, данные сохранены в томе ah-data"
    exit 0
    ;;
  logs)
    require_docker
    exec docker compose logs -f app
    ;;
  status)
    require_docker
    ensure_env
    compose ps
    echo
    step "Порты наружу"
    compose port app 8000 2>/dev/null || warn "контейнер не запущен"
    exit 0
    ;;
esac

[ "$LOCAL" -eq 1 ] && run_local

require_docker
ensure_env

if [ "$FRESH" -eq 1 ]; then
  step "Удаление прежних данных"
  compose down -v >/dev/null 2>&1 || true
  ok "том с базой удалён"
fi

if [ "$BUILD" -eq 1 ]; then
  step "Сборка образа (фронтенд + бэкенд)"
  compose build
  ok "образ собран"
fi

step "Запуск контейнера"
compose up -d
ok "контейнер запущен"

# миграции и наполнение справочников выполняет entrypoint внутри контейнера
step "Миграции и справочники"
for _ in $(seq 1 40); do
  logs="$(compose logs app 2>&1 || true)"
  if echo "$logs" | grep -q "seed ok"; then
    echo "$logs" | grep -E "Running upgrade" | tail -3 | sed 's/^[^|]*| */  /'
    echo "$logs" | grep "seed ok" | tail -1 | sed 's/^[^|]*| */  /'
    ok "база готова"
    break
  fi
  sleep 1
done

if ! wait_ready "http://localhost:${APP_PORT}" 60; then
  echo
  warn "приложение не ответило вовремя, последние строки лога:"
  compose logs --tail 25 app
  exit 1
fi

report_ready "http://localhost:${APP_PORT}"

echo
step "Порты наружу (должна быть ровно одна строка)"
compose port app 8000 | sed 's/^/  /'

echo
printf '%sAnimeHub готов: http://localhost:%s%s\n' "$B" "$APP_PORT" "$N"
printf '%s  логи:      ./start.sh --logs%s\n' "$D" "$N"
printf '%s  остановка: ./start.sh --stop%s\n' "$D" "$N"
printf '%s  с нуля:    ./start.sh --fresh%s\n' "$D" "$N"
