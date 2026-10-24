FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    CHURCHYEAR_HOST=0.0.0.0 \
    CHURCHYEAR_PORT=5309

WORKDIR /app

RUN pip install --no-cache-dir requests beautifulsoup4 markdown

COPY server.py churchyear.py get_texts.py passage_lookup.py lectionary_catalog.py lectionary.db ./
COPY static ./static

RUN useradd --system --no-create-home appuser
USER appuser

EXPOSE 5309

CMD ["python", "server.py"]
