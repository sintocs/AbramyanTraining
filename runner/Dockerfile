# Dockerfile сервиса раннера.
#
# Сам сервис не привилегирован: он лишь вызывает docker CLI, чтобы запускать
# одноразовые контейнеры-песочницы. Поэтому ему нужен доступ к сокету Docker
# (монтируется в compose). В продакшене предпочтительнее вынести запуск
# контейнеров на отдельный хост (Docker-outside-of-Docker).

FROM python:3.12-slim AS base

# GID группы docker на хосте (обычно 999). Передаётся при сборке:
#   docker build --build-arg DOCKER_GID=$(stat -c '%g' /var/run/docker.sock) .
ARG DOCKER_GID=999

# Пользователь без прав root + членство в группе сокета Docker.
RUN groupadd --gid 10001 runner \
    && useradd --uid 10001 --gid runner --create-home --shell /usr/sbin/nologin runner \
    && (getent group "${DOCKER_GID}" >/dev/null \
        || groupadd --gid "${DOCKER_GID}" dockerhost) \
    && usermod -aG "$(getent group "${DOCKER_GID}" | cut -d: -f1)" runner

# Клиент docker + зависимости сервиса.
RUN apt-get update \
 && apt-get install -y --no-install-recommends docker.io \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir "fastapi>=0.115" "uvicorn[standard]>=0.30" "pydantic>=2.7"

COPY shared/contract.py /app/shared/contract.py
COPY shared/__init__.py /app/shared/__init__.py
COPY runner/execute.py /app/runner/execute.py
COPY runner/server.py /app/runner/server.py
COPY runner/__init__.py /app/runner/__init__.py

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8001 \
    RUNNER_SANDBOX_ENABLED=1

USER runner
EXPOSE 8001
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/healthz',timeout=2).status==200 else 1)"

CMD ["python", "-m", "uvicorn", "runner.server:app", "--host", "0.0.0.0", "--port", "8001"]
