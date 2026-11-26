FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir \
    fastapi "uvicorn[standard]" "psycopg[binary,pool]" "pydantic[email]" \
    pydantic-settings "python-jose[cryptography]" bcrypt pyotp python-multipart \
    httpx beautifulsoup4 lxml scrapy pypdf pdfplumber openpyxl

COPY apps/api ./apps/api
COPY collectors ./collectors
COPY processing ./processing
COPY workflows ./workflows
COPY database ./database
COPY scripts ./scripts

EXPOSE 8000

CMD ["sh", "-c", "python scripts/migrate.py && uvicorn apps.api.main:app --host 0.0.0.0 --port 8000"]
