FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

RUN useradd --create-home --uid 10001 appuser
WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=appuser:appuser app ./app
RUN mkdir -p /srv/data && chown appuser:appuser /srv/data
VOLUME ["/srv/data"]
USER appuser
EXPOSE 8000

# Un solo worker: los locks por candidato son de proceso y el store es SQLite.
CMD ["uvicorn", "app.main:app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
