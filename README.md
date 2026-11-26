# AbramyanTraining — тренажёр по задачнику М. Э. Абрамяна

Веб-тренажёр по программированию: каталог задач, страница задачи с редактором
Python, изолированная проверка решений, прогресс и серии.

**Стек:** Python 3.12 · Django 5 + DRF · HTMX + Alpine.js · Tailwind CSS ·
PostgreSQL 16 · Redis · Celery · FastAPI-раннер в Docker-песочнице.

**Онлайн-демо:** <https://sintocs.github.io/AbramyanTraining/> — статическая
версия с проверкой решений прямо в браузере (Pyodide), без сервера и регистрации.

---

## Содержание

- [Онлайн-демо](#онлайн-демо)
- [Требования](#требования)
- [Запуск](#запуск)
  - [Вариант A. Всё в Docker](#вариант-a-всё-в-docker-одна-команда)
  - [Вариант B. Локально, без Docker](#вариант-b-локально-без-docker-windows--macos--linux)
  - [Вариант C. Локально с очередью](#вариант-c-локально-с-очередью-ближе-к-продакшену)
- [Проверки](#проверки)
- [Частые проблемы](#частые-проблемы)
- [Порты](#порты)
- [Структура](#структура)
- [Как работает проверка](#как-работает-проверка)
- [Контент](#контент)
- [Документация API](#документация-api)
- [Переменные окружения](#переменные-окружения)
- [Лицензия и контент](#лицензия-и-контент)

---

## Онлайн-демо

<https://sintocs.github.io/AbramyanTraining/>

Статическая версия собирается из тех же Django-шаблонов и публикуется на
GitHub Pages. Решения проверяются в браузере: Pyodide (Python 3.12) в Web
Worker, те же вердикты и diff по первому упавшему тесту.

Что работает: каталог с поиском и фильтрами, условия задач, редактор кода,
подсказки, разбор ошибок. Чего нет: аккаунтов, сохранения прогресса и
серверной изоляции — это возможно только в полной версии (варианты A/B/C).

Сборка локально:

```bash
python backend/manage.py seed_demo --no-user
python backend/manage.py build_static --output site
python -m http.server 8088 --directory site   # http://127.0.0.1:8088
```

Публикация — автоматически из `main` через `.github/workflows/pages.yml`.

---

## Требования

| Инструмент | Версия | Нужен для |
|---|---|---|
| Python | 3.12 | Django, раннер |
| [uv](https://docs.astral.sh/uv/) | ≥ 0.4 | зависимости и venv |
| Node.js + npm | ≥ 20 | сборка Tailwind CSS |
| Docker + Compose | ≥ 24 | вариант A, Docker-песочница |
| GNU Make | опционально | короткие команды (Linux/macOS/Git Bash) |
| Playwright Chromium | — | e2e (`make e2e`) |

Файл `.python-version` фиксирует 3.12: `uv` сам возьмёт нужный интерпретатор.

---

## Запуск

### Вариант A. Всё в Docker (одна команда)

```bash
make env                 # создаст .env со случайными SECRET_KEY и RUNNER_API_TOKEN
make up                  # = docker compose up --build -d
```

`make env` обязателен: compose требует непустой `RUNNER_API_TOKEN`. Без Make
выполните `uv run --no-project python scripts/gen_env.py`, затем
`docker compose up --build -d`.

Демо-контент и браузер:

```bash
docker compose exec web python manage.py seed_demo
# http://localhost:8000 — demo@example.com / demo12345
```

Поднимаются: `postgres`, `redis`, `migrate` (одноразовый: миграции +
collectstatic), `web` (gunicorn), `worker` (Celery, очередь `judge`),
`runner` (FastAPI + docker CLI для одноразовых песочниц).

Полезное:

```bash
make ps      # статус сервисов
make logs    # логи web/worker/runner
make down    # остановить, данные в volume сохраняются
docker compose down -v   # остановить и удалить БД
```

> **Linux-требование.** Раннер монтирует `/var/run/docker.sock`, чтобы
> запускать одноразовые контейнеры-песочницы. Передайте GID сокета, иначе
> получите `permission denied`:
>
> ```bash
> DOCKER_GID=$(stat -c '%g' /var/run/docker.sock) docker compose up --build -d
> ```
>
> Docker Desktop (macOS/Windows) сокет по этому пути не отдаёт — используйте
> вариант B.

### Вариант B. Локально, без Docker (Windows / macOS / Linux)

```bash
# 1. Зависимости Python и CSS
uv sync --extra dev
cd frontend && npm ci && npm run build && cd ..

# 2. Конфигурация
cp .env.example .env         # Windows PowerShell: Copy-Item .env.example .env
# по умолчанию: DATABASE_URL пусто → SQLite, RUNNER_MODE=sync

# 3. База и демо-контент
.venv/Scripts/python.exe backend/manage.py migrate      # Linux/macOS: .venv/bin/python
.venv/Scripts/python.exe backend/manage.py seed_demo

# 4. Сервер
.venv/Scripts/python.exe backend/manage.py runserver     # http://127.0.0.1:8000
```

То же самое через `make` — если Make установлен (Linux, macOS, Git Bash;
в Windows `choco install make`). Цели повторяют шаги выше:

```bash
make env       # .env со случайными секретами
make install   # uv sync + npm ci
make css       # Tailwind
make migrate
make seed
make run
```

`make help` печатает все цели с описаниями.

**Вход:** `demo@example.com` / `demo12345`, либо регистрация с нуля.
Гостем можно решать задачи без аккаунта — прогресс перенесётся при регистрации.

Проверка решений в этом режиме идёт **в процессе Django** (`RUNNER_MODE=sync`)
через локальный раннер-подпроцесс — только для разработки. В продакшене
используйте `RUNNER_MODE=celery`.

Опционально — отдельный раннер как HTTP-сервис:

```bash
make runner      # uvicorn runner.server:app --port 8001
curl -s localhost:8001/healthz
# затем в .env: RUNNER_URL=http://127.0.0.1:8001, RUNNER_MODE=celery
```

### Вариант C. Локально с очередью (ближе к продакшену)

```bash
# 1. PostgreSQL и Redis
docker compose up -d postgres redis

# 2. В .env раскомментируйте:
#    DATABASE_URL=postgres://trainer:trainer@localhost:5432/trainer
#    REDIS_URL=redis://localhost:6379/0
#    CELERY_BROKER_URL=redis://localhost:6379/0
#    RUNNER_MODE=celery
#    RUNNER_URL=http://127.0.0.1:8001

# 3. Три терминала
make migrate && make seed
make runner     # :8001 — исполнение кода
make worker     # Celery, очередь judge
make run        # :8000 — Django
```

`RUNNER_SANDBOX_ENABLED=1` включает Docker-изоляцию раннера; без него код
исполняется подпроцессом (только для разработки).

### Проверки

```bash
make check      # ruff check + mypy strict + pytest
make cov        # покрытие
make fmt        # автоформат
make e2e        # браузерные тесты
```

Для e2e один раз скачайте браузер:

```bash
.venv/Scripts/python.exe -m playwright install chromium
# Linux CI: -m playwright install --with-deps chromium
```

Текущее состояние: **167 тестов + 2 e2e**, mypy strict — 0 ошибок, ruff — чисто.

---

## Частые проблемы

| Симптом | Решение |
|---|---|
| `uv trampoline failed to canonicalize script path` | Папку проекта переименовали или переместили. Удалите `.venv` и выполните `uv sync --extra dev`. |
| Тесты падают с `'super' object has no attribute 'dicts'` | Venv собран на Python 3.14 вместо 3.12. Проверьте `python -V`, пересоздайте: `uv venv --python 3.12 .venv && uv sync --extra dev`. |
| Страница без стилей | Не собран Tailwind: `make css`. |
| `DisallowedHost` / 400 Bad Request | Добавьте хост в `ALLOWED_HOSTS` в `.env`. |
| CSRF-ошибка за прокси | Задайте `CSRF_TRUSTED_ORIGINS=https://ваш-домен`. |
| Решение висит в статусе «В очереди» | Не запущен воркер или Redis. Локально проще `RUNNER_MODE=sync`. |
| `RunnerUnavailableError` | Раннер не отвечает: `make runner` или проверьте `RUNNER_URL`. |
| `permission denied` на `/var/run/docker.sock` | Задайте `DOCKER_GID` (см. вариант A). |
| Порт 8000 занят | `runserver 127.0.0.1:8010` либо остановите прежний процесс. |
| `git push` просит пароль GitHub | Нужен Personal Access Token (scope `repo`), а не пароль аккаунта. |

---

## Порты

| Порт | Сервис |
|---|---|
| 8000 | Django / gunicorn |
| 8001 | раннер (FastAPI), только локально |
| 5432 | PostgreSQL (в compose не публикуется) |
| 6379 | Redis (в compose не публикуется) |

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
scripts/            вспомогательные скрипты (генерация .env)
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
python backend/manage.py import_tasks backend/content/fixtures/seed_begin.json
python backend/manage.py import_tasks backend/content/fixtures/seed_integer.json
```

Экспорт раздела обратно в JSON:

```bash
python backend/manage.py shell -c "
import json
from content.models import Section
from content.importer import export_section
print(json.dumps(export_section(Section.objects.get(slug='begin')), ensure_ascii=False, indent=2))
" > begin.json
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
