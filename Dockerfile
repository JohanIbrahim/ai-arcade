# One image recipe for the four Python services. Build with --build-arg SERVICE=gateway|mystery|kitchen|quiz.
# The repo layout is kept (/app/shared, /app/harness, /app/<service>) so imports work as in development.
FROM python:3.12-slim

ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/shared:/app/harness \
    ARCADE_BIND_HOST=0.0.0.0 \
    ARCADE_DATA_DIR=/data \
    HOME=/data \
    SERVICE_NAME=${SERVICE}

RUN test -n "${SERVICE}" \
    && groupadd --system --gid 10001 arcade \
    && useradd --system --uid 10001 --gid arcade --home-dir /data --no-create-home --shell /usr/sbin/nologin arcade

WORKDIR /app
COPY ${SERVICE}/requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip && pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY shared/ /app/shared/
COPY harness/ /app/harness/
COPY docker/entrypoint.sh docker/make_secrets.py /app/docker/
COPY ${SERVICE}/ /app/${SERVICE}/
RUN rm -rf /app/${SERVICE}/tests /app/${SERVICE}/.venv \
    && mkdir -p /data /secrets \
    && chown arcade:arcade /data /secrets \
    && chmod 0700 /data \
    && chmod 0755 /app/docker/entrypoint.sh

USER arcade
WORKDIR /app/${SERVICE}
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["serve"]
