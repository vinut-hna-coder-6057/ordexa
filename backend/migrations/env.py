import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import (
    initialize_sqlite_parent,
    production_mode,
    validate_production_database_url,
)
from app.database import Base, DEFAULT_DATABASE_URL, EVALUATION_MODE
from app.evaluation.storage import resolve_database_url
from app import models  # noqa: F401


config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
configured_url = resolve_database_url(
    os.getenv("ORDEXA_DATABASE_URL"),
    DEFAULT_DATABASE_URL,
    evaluation_mode=EVALUATION_MODE,
)
if production_mode():
    validate_production_database_url(configured_url)
initialize_sqlite_parent(configured_url)
config.set_main_option(
    "sqlalchemy.url",
    configured_url.replace("%", "%%"),
)
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
