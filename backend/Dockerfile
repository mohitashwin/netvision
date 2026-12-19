# NetVision backend image — FastAPI via `python -m app.main`.
# Migrations are run by the compose `command` (alembic upgrade head) before
# the server starts, so a fresh volume self-initializes.
FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Non-root runtime user.
RUN groupadd --system nvapp && useradd --system --gid nvapp --create-home nvapp

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN chown -R nvapp:nvapp /app
USER nvapp

EXPOSE 8001
CMD ["python", "-m", "app.main"]
