import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Local settings; explicit environment variables take precedence.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app.auth import require_admin
from app.auth import router as auth_router
from app.database import engine, init_db
from app.models.researcher import Researcher
from app.api.researchers import router as researchers_router
from app.models.resource import Resource
from app.api.resources import router as resources_router
from app.models.publication import Publication
from app.api.publications import router as publications_router
from app.api.forms import router as forms_router
from app.api.attributions import router as attributions_router
from app.api.reports import router as reports_router
from app.api.departments import router as departments_router
from app.api.dashboard import router as dashboard_router
from app.api.settings import router as settings_router
from app.models.forms import FormBatch, FormQuestion, SyncedFormResponse
from app.models.publication_resource import PublicationResource  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="SCRC Impact Intelligence Platform",
    version="0.1.0",
    lifespan=lifespan,
)

# Signed session cookie for admin sign-in (app/auth.py). HTTPS-only in production.
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SECRET_KEY"],
    max_age=12 * 3600,
    https_only=os.getenv("APP_ENV") == "production",
)

app.include_router(auth_router)

# Every data route needs a signed-in admin. Only "/", "/health/db" and /auth/* are public.
_admin = [Depends(require_admin)]
for _router in (
    researchers_router,
    resources_router,
    publications_router,
    forms_router,
    attributions_router,
    reports_router,
    departments_router,
    dashboard_router,
    settings_router,
):
    app.include_router(_router, dependencies=_admin)


@app.get("/")
def health_check():
    return {"status": "ok"}


@app.get("/health/db")
def database_health_check():
    """Readiness check: confirms the database is reachable."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ok"}
