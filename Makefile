# Тренажёр по задачнику М. Э. Абрамяна.
# `make help` — список команд.

ifeq ($(OS),Windows_NT)
	PY := .venv/Scripts/python.exe
else
	PY := .venv/bin/python
endif

.DEFAULT_GOAL := help
.PHONY: help env install css migrate seed run worker runner test e2e cov lint fmt type check up down ps logs

help: ## Список команд
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

env: ## Создать .env со случайными SECRET_KEY и RUNNER_API_TOKEN
	$(PY) -c "import pathlib,secrets;p=pathlib.Path('.env');p.write_text(pathlib.Path('.env.example').read_text(encoding='utf-8').replace('SECRET_KEY=dev-insecure-change-me','SECRET_KEY='+secrets.token_urlsafe(50)).replace('RUNNER_API_TOKEN=','RUNNER_API_TOKEN='+secrets.token_urlsafe(32)),encoding='utf-8');print('.env создан')"

install: ## Зависимости Python + Tailwind
	uv sync --extra dev
	cd frontend && npm ci

css: ## Собрать Tailwind (backend/static/css/app.css)
	cd frontend && npm run build

migrate: ## Применить миграции
	$(PY) backend/manage.py migrate

seed: ## Демо-контент (10 задач, demo@example.com / demo12345)
	$(PY) backend/manage.py seed_demo

run: ## Django dev-сервер :8000
	$(PY) backend/manage.py runserver

worker: ## Celery-воркер проверок
	$(PY) -m celery -A config worker -Q judge -l info --workdir backend

runner: ## Раннер локально :8001 (без Docker-изоляции)
	$(PY) -m uvicorn runner.server:app --host 127.0.0.1 --port 8001 --reload

test: ## Тесты
	$(PY) -m pytest -q

e2e: ## Браузерные тесты (нужен playwright install chromium)
	$(PY) -m pytest backend/tests/e2e -m e2e -q

cov: ## Тесты + покрытие
	$(PY) -m pytest -q --cov=backend --cov-report=term-missing --cov-report=html

lint: ## ruff check
	$(PY) -m ruff check .

fmt: ## ruff format + autofix
	$(PY) -m ruff format .
	$(PY) -m ruff check . --fix

type: ## mypy strict
	$(PY) -m mypy .

check: lint type test ## Всё: линт, типы, тесты

up: ## Весь стек в Docker
	docker compose up --build -d
	docker compose ps

down: ## Остановить стек
	docker compose down

ps: ## Статус сервисов
	docker compose ps

logs: ## Логи web/worker/runner
	docker compose logs -f web worker runner
