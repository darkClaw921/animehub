.PHONY: up fresh local down build logs shell test migrate seed clean

up:
	./start.sh

fresh:
	./start.sh --fresh

local:
	./start.sh --local

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f app

shell:
	docker compose exec app sh

ports:
	@echo "Проброшенные наружу порты (должна быть ровно одна строка):"
	@docker compose port app 8000

test:
	cd backend && .venv/bin/python -m pytest -q

migrate:
	cd backend && .venv/bin/alembic upgrade head

revision:
	cd backend && .venv/bin/alembic revision --autogenerate -m "$(m)"

seed:
	cd backend && .venv/bin/python -m app.seed

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

clean:
	rm -rf backend/.venv frontend/node_modules frontend/dist backend/app/static
