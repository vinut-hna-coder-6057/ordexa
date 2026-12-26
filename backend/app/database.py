import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import (
    initialize_sqlite_parent,
    load_environment,
    production_mode,
    validate_production_database_url,
)
from app.evaluation.storage import evaluation_mode_enabled, resolve_database_url


load_environment()
BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = f"sqlite:///{(BACKEND_DIR / 'data' / 'ordexa_commerce.sqlite3').as_posix()}"
EVALUATION_MODE = evaluation_mode_enabled()
PRODUCTION_MODE = production_mode()
configured_database_url = os.getenv("ORDEXA_DATABASE_URL")
if PRODUCTION_MODE and not configured_database_url:
    raise RuntimeError("Production requires ORDEXA_DATABASE_URL.")
DATABASE_URL = resolve_database_url(
    configured_database_url,
    DEFAULT_DATABASE_URL,
    evaluation_mode=EVALUATION_MODE,
)
if PRODUCTION_MODE:
    validate_production_database_url(DATABASE_URL)
initialize_sqlite_parent(DATABASE_URL)

engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False, "timeout": 30}

engine = create_engine(DATABASE_URL, **engine_options)
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db():
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
