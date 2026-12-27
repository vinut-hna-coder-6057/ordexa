import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import (
    database_connect_args,
    initialize_sqlite_parent,
    load_environment,
    normalize_database_url,
    production_mode,
    validate_production_database_url,
)
from app.evaluation.storage import evaluation_mode_enabled, resolve_database_url


load_environment()
BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = f"sqlite:///{(BACKEND_DIR / 'data' / 'ordexa_commerce.sqlite3').as_posix()}"
EVALUATION_MODE = evaluation_mode_enabled()
PRODUCTION_MODE = production_mode()
MYSQL_POOL_RECYCLE_SECONDS = 300


def resolve_configured_database_url() -> str:
    """Resolve the current process URL for app startup or an Alembic run."""
    configured_url = os.getenv("ORDEXA_DATABASE_URL")
    in_production = production_mode()
    if in_production and not configured_url:
        raise RuntimeError("Production requires ORDEXA_DATABASE_URL.")
    database_url = resolve_database_url(
        configured_url,
        DEFAULT_DATABASE_URL,
        evaluation_mode=evaluation_mode_enabled(),
    )
    if in_production:
        database_url = validate_production_database_url(database_url)
    else:
        database_url = normalize_database_url(database_url)
    # This also fail-closes on a MySQL configuration without its verified CA.
    database_connect_args(database_url, os.getenv("ORDEXA_MYSQL_CA_CERT"))
    initialize_sqlite_parent(database_url)
    return database_url


DATABASE_URL = resolve_configured_database_url()

engine_options = {"pool_pre_ping": True}
engine_options["connect_args"] = database_connect_args(
    DATABASE_URL,
    os.getenv("ORDEXA_MYSQL_CA_CERT"),
)
if DATABASE_URL.startswith("mysql+"):
    engine_options["pool_recycle"] = MYSQL_POOL_RECYCLE_SECONDS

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
