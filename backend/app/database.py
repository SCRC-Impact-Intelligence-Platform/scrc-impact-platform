# app/database.py

import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "local.db"

# DATABASE_URL selects the database. Explicit environment variables win; otherwise
# only DATABASE_URL is read from backend/.env (so every entry point, including the
# CLIs, agrees). Without it, a SQLite file next to the backend package is used.
#   SQLite:     sqlite:////absolute/path/to/file.db
#   SQL Server: mssql+pyodbc://user:password@host:1433/db?driver=ODBC+Driver+18+for+SQL+Server
DATABASE_URL = (
    os.environ.get("DATABASE_URL")
    or dotenv_values(BACKEND_DIR / ".env").get("DATABASE_URL")
    or f"sqlite:///{DEFAULT_DB_PATH}"
)


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # FastAPI runs sync endpoints in a thread pool, so SQLite connections cross threads.
        return create_engine(url, connect_args={"check_same_thread": False})
    # pool_pre_ping replaces connections the server has dropped.
    return create_engine(url, pool_pre_ping=True)


engine = make_engine(DATABASE_URL)

SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def init_db(bind: Engine | None = None) -> None:
    """Create any missing tables for every model (never alters or drops existing ones)."""
    import app.models  # noqa: F401 - register every table before create_all

    Base.metadata.create_all(bind=bind or engine)


def get_db():
    with SessionLocal() as db:
        yield db
