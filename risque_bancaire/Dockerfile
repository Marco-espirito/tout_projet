FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system sentinel && useradd --system --gid sentinel sentinel

COPY requirements.txt ./
RUN python -m pip install --upgrade pip && python -m pip install -r requirements.txt

COPY --chown=sentinel:sentinel app ./app
COPY --chown=sentinel:sentinel ml ./ml
COPY --chown=sentinel:sentinel alembic ./alembic
COPY --chown=sentinel:sentinel alembic.ini docker-entrypoint.sh ./

RUN chmod +x /app/docker-entrypoint.sh
USER sentinel

EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
