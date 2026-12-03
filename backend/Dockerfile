FROM python:3.14-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
RUN apt-get update && apt-get install -y --no-install-recommends libgdal36 && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY pyproject.toml /app/
COPY static/ /app/static/
COPY templates/ /app/templates/
RUN useradd --system --create-home mobi && mkdir -p /app/media /app/private_media /app/beat && chown mobi /app/media /app/private_media /app/beat
ENV RUFF_CACHE_DIR=/tmp/ruff
USER mobi
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000", "--noreload", "--insecure"]
