# Тренажёр по задачнику М. Э. Абрамяна

Веб-тренажёр по программированию: каталог задач, страница задачи с редактором
Python, изолированная проверка решений, прогресс и серии.

**Стек:** Python 3.12 · Django 5 + DRF · HTMX + Alpine.js · Tailwind CSS ·
PostgreSQL 16 · Redis · Celery · FastAPI-раннер в Docker-песочнице.

---

## Быстрый старт (Docker, одна команда)

```bash
cp .env.example .env          # или: make env — сгенерирует SECRET_KEY и RUNNER_API_TOKEN
make up                       # или: docker compose up --build -d
```

Дальше:

```bash
docker compose exec web python manage.py seed_demo   # демо-контент
open http://localhost:8000                            # demo@example.com / demo12345
```

Что поднимается: `postgres`, `redis`, `migrate` (одноразовый), `web`
(gunicorn), `worker` (Celery), `runner` (FastAPI + docker CLI).

> **Linux-требование.** Раннер монтирует `/var/run/docker.sock`, чтобы
> запускать одноразовые контейнеры-песочницы. Передайте GID сокета:
> `DOCKER_GID=$(stat -c '%g' /var/run/docker.sock) docker compose up --build -d`.

---

## Локальная разработка (без Docker)

```bash
uv sync --extra dev
cd frontend && npm ci && npm run build && cd ..

cp .env.example .env
# для локалки: DATABASE_URL= (пусто → SQLite), RUNNER_MODE=sync

.venv/Scripts/python.exe backend/manage.py migrate
.venv/Scripts/python.exe backend/manage.py seed_demo
.venv/Scripts/python.exe backend/manage.py runserver
```

Проверка решений в этом режиме идёт **в процессе Django** (`RUNNER_MODE=sync`)
через локальный раннер-подпроцесс — только для разработки. В продакшене
используйте `RUNNER_MODE=celery`.

Опционально — отдельный раннер:

```bash
.venv/Scripts/python.exe -m uvicorn runner.server:app --port 8001
# затем в .env: RUNNER_MODE=celery, RUNNER_URL=http://127.0.0.1:8001
```

---

## Проверки качества

```bash
make check      # ruff check + mypy strict + pytest
make cov        # покрытие
make e2e        # браузерные тесты (нужен playwright install chromium)
make fmt        # автоформат
```

Текущее состояние: **167 тестов + 2 e2e**, mypy strict — 0 ошибок, ruff — чисто.

---

## Структура

```
backend/            Django-проект
  accounts/         пользователи, гости, OAuth
  content/          разделы, задачи, тесты, подсказки, импорт
  practice/         отправки, вердикты, прогресс, Celery-задачи
  api/              DRF + OpenAPI (/api/v1/, /api/docs/)
  web/              HTML-страницы, i18n-словарь, health-check
  templates/        Django-шаблоны
  static/           собранный CSS, JS (htmx, alpine, редактор)
  tests/            pytest (167 тестов)
    e2e/            браузерные сценарии Playwright (регистрация → AC → прогресс)
runner/             FastAPI-раннер + Docker-песочница
shared/contract.py  единый контракт веб ↔ раннер (Pydantic)
frontend/           исходники Tailwind
docker-compose.yml  весь стек
```

---

## Как работает проверка

1. Пользователь отправляет код → создаётся `Submission` (`client_token`
   обеспечивает идемпотентность повторных кликов).
2. Celery-задача `judge_submission` собирает `RunRequest` из тестов задачи.
3. Раннер исполняет код **в одноразовом контейнере**
   (`--network none --read-only --cap-drop ALL --user 65534:65534`, лимиты
   CPU/RAM/pids/времени), сравнивает вывод с эталоном с нормализацией пробелов.
4. Вердикт: `OK`, `WA`, `RE`, `TLE`, `MLE`, `OLE`, `CE`, `IE`. Показывается
   diff по первому упавшему тесту + гипотезы о причине ошибки.
5. Код пользователя **никогда** не исполняется в веб-процессе.

---

## Контент

Задачи не хардкодятся в шаблонах: всё в БД, с полями `source`/`attribution`.

```bash
python backend/manage.py import_tasks content/fixtures/seed_begin.json
python backend/manage.py export_section begin > begin.json
```

Формат — JSON (разделы → задачи → переводы, тесты, подсказки, решения).
Импорт атомарный: при ошибке валидации ничего не записывается.

---

## Документация API

* Swagger UI — `/api/docs/`
* OpenAPI-схема — `/api/schema/`
* Health — `/healthz` (и `/healthz?deep=1` с проверкой раннера)

---

## Переменные окружения

См. `.env.example`. Секреты — только в env, в репозиторий не коммитятся.

| Переменная | Назначение |
|---|---|
| `SECRET_KEY` | Django secret (обязательно сменить) |
| `DATABASE_URL` | `postgres://...`; пусто → SQLite |
| `REDIS_URL`, `CELERY_BROKER_URL` | брокер и кэш |
| `RUNNER_MODE` | `celery` (прод) или `sync` (локально) |
| `RUNNER_URL`, `RUNNER_API_TOKEN` | адрес и токен раннера |
| `SENTRY_DSN` | опционально, ошибки и трейсы |

---

## Лицензия и контент

Тексты задач — собственные переформулировки либо контент, загруженный
пользователем; происхождение фиксируется в `source`/`attribution`.
Дословные защищённые тексты задачника в репозиторий не включены.
