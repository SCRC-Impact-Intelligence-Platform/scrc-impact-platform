# Build from the repo root: docker build -f backend/Dockerfile .
FROM python:3.12-slim-bookworm

# Microsoft ODBC Driver 18 for SQL Server (needed by pyodbc), plus Pango, HarfBuzz
# and a font, which WeasyPrint needs to render PDF reports.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl gnupg \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && rm -rf /var/lib/apt/lists/*

COPY backend /srv/backend
WORKDIR /srv/backend
RUN pip install --no-cache-dir ".[mssql]"

# Tables are created on startup (create_all); no migrations are run.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
