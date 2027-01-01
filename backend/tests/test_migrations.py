import importlib.util
import json
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect
from pathlib import Path
from app.models import Restaurant


BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
CATALOG_SNAPSHOT = MIGRATIONS_DIR / "data" / "0007_restaurant_catalog.json"


def _alembic_config():
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR.resolve()))
    return config


def _restaurant_migration():
    path = MIGRATIONS_DIR / "versions" / "0007_restaurant_catalog.py"
    spec = importlib.util.spec_from_file_location("restaurant_catalog_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_fresh_sqlite_migration_schema_and_idempotent_head(tmp_path, monkeypatch):
    database_path = tmp_path / "migration.sqlite3"
    monkeypatch.setenv("ORDEXA_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    monkeypatch.chdir(tmp_path)
    config = _alembic_config()

    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    schema = inspect(engine)
    expected = {
        "users", "user_profiles", "carts", "cart_items", "orders",
        "order_items", "pending_order_confirmations", "alembic_version",
        "evaluation_token_rate_limits", "pending_cancellation_confirmations",
        "restaurants",
    }
    assert expected.issubset(set(schema.get_table_names()))
    assert schema.get_foreign_keys("carts")[0]["referred_table"] == "users"
    assert schema.get_foreign_keys("orders")[0]["referred_table"] == "users"
    assert schema.get_foreign_keys("pending_order_confirmations")[0]["referred_table"] == "users"
    assert any(index["name"] == "ix_orders_user_created" for index in schema.get_indexes("orders"))
    assert any(
        constraint["name"] == "ck_orders_status"
        for constraint in schema.get_check_constraints("orders")
    )
    assert any(
        constraint["name"] == "uq_cart_dish"
        for constraint in schema.get_unique_constraints("cart_items")
    )
    for table in ("orders", "pending_order_confirmations"):
        columns = {column["name"] for column in schema.get_columns(table)}
        assert {
            "prep_minutes", "travel_minutes", "eta_minutes", "distance_km",
            "eta_unavailable_reason",
        } <= columns
    approval_columns = {column["name"] for column in schema.get_columns("pending_order_confirmations")}
    assert {
        "profile_snapshot", "approved_at", "approval_fingerprint",
        "budget_acknowledged_at", "budget_acknowledged_total",
        "large_order_acknowledged_at", "large_order_acknowledged_total",
    } <= approval_columns
    cancellation_columns = {
        column["name"]
        for column in schema.get_columns("pending_cancellation_confirmations")
    }
    assert {
        "confirmation_id", "user_id", "order_id", "order_status",
        "order_snapshot", "created_at", "expires_at", "consumed_at",
    } <= cancellation_columns
    with engine.connect() as connection:
        assert connection.execute(
            sa.text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "0007_restaurant_catalog"
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM restaurants")
        ).scalar_one() == 120
        migrated_ids = connection.execute(
            sa.text("SELECT id FROM restaurants ORDER BY id")
        ).scalars().all()
        migrated_rows = connection.execute(
            sa.text("SELECT * FROM restaurants ORDER BY id")
        ).mappings().all()
    source_rows = sorted(
        json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8")),
        key=lambda row: row["id"],
    )
    source_ids = [row["id"] for row in source_rows]
    assert migrated_ids == source_ids
    for migrated, source in zip(migrated_rows, source_rows):
        assert dict(migrated) == source
    assert {
        column["name"] for column in schema.get_columns("restaurants")
    } == set(Restaurant.__table__.columns.keys())
    assert isinstance(Restaurant.__table__.c.lat.type, sa.Double)
    assert isinstance(Restaurant.__table__.c.lng.type, sa.Double)
    assert isinstance(Restaurant.__table__.c.rating.type, sa.Double)
    assert any(
        index["name"] == "ix_evaluation_token_rate_limit_window"
        for index in schema.get_indexes("evaluation_token_rate_limits")
    )

    migration = _restaurant_migration()
    with engine.begin() as connection:
        connection.execute(
            sa.text("DELETE FROM restaurants WHERE id IN (:first_id, :second_id)"),
            {"first_id": migrated_ids[0], "second_id": migrated_ids[1]},
        )
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
    with engine.connect() as connection:
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM restaurants")
        ).scalar_one() == 120
    engine.dispose()


def test_0007_does_not_overwrite_conflicting_existing_catalog_data(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "conflicting-catalog.sqlite3"
    monkeypatch.setenv("ORDEXA_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    config = _alembic_config()
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    restaurant_id = json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8"))[0]["id"]
    with engine.begin() as connection:
        connection.execute(
            sa.text("UPDATE restaurants SET name = 'Manually edited' WHERE id = :id"),
            {"id": restaurant_id},
        )

    migration = _restaurant_migration()
    with pytest.raises(RuntimeError, match="will not overwrite"):
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

    with engine.connect() as connection:
        assert connection.execute(
            sa.text("SELECT name FROM restaurants WHERE id = :id"),
            {"id": restaurant_id},
        ).scalar_one() == "Manually edited"
    engine.dispose()


def test_0007_has_one_head_and_follows_0006():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    scripts = ScriptDirectory.from_config(_alembic_config())
    assert scripts.get_heads() == ["0007_restaurant_catalog"]
    assert scripts.get_revision("0007_restaurant_catalog").down_revision == (
        "0006_pending_cancellation_confirmations"
    )


def test_0007_catalog_loader_rejects_missing_malformed_and_incomplete_data(
    tmp_path,
):
    migration = _restaurant_migration()
    with pytest.raises(RuntimeError, match="Could not read"):
        migration._load_catalog(tmp_path / "missing.json")

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{", encoding="utf-8")
    with pytest.raises(RuntimeError, match="not valid JSON"):
        migration._load_catalog(malformed)

    records = json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8"))
    records.pop()
    with pytest.raises(RuntimeError, match="exactly 120 records"):
        migration._validate_catalog(records, CATALOG_SNAPSHOT)

    records = json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8"))
    del records[0]["rating"]
    with pytest.raises(RuntimeError, match="missing or unexpected fields"):
        migration._validate_catalog(records, CATALOG_SNAPSHOT)


def test_0007_catalog_loader_rejects_duplicate_ids_and_invalid_fields():
    migration = _restaurant_migration()
    records = json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8"))
    records[1]["id"] = records[0]["id"]
    with pytest.raises(RuntimeError, match="duplicate ID"):
        migration._validate_catalog(records, CATALOG_SNAPSHOT)

    records = json.loads(CATALOG_SNAPSHOT.read_text(encoding="utf-8"))
    records[0]["price_band"] = 5
    with pytest.raises(RuntimeError, match="invalid price_band"):
        migration._validate_catalog(records, CATALOG_SNAPSHOT)


def test_0007_preserves_existing_0006_user_data(tmp_path, monkeypatch):
    database_path = tmp_path / "upgrade-from-0006.sqlite3"
    monkeypatch.setenv("ORDEXA_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    config = _alembic_config()
    command.upgrade(config, "0006_pending_cancellation_confirmations")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "INSERT INTO users (id, email, password_hash, is_evaluation, created_at) "
                "VALUES (:id, :email, NULL, 0, CURRENT_TIMESTAMP)"
            ),
            {"id": "preserved-user", "email": "preserved@example.test"},
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.execute(
            sa.text("SELECT email FROM users WHERE id = 'preserved-user'")
        ).scalar_one() == "preserved@example.test"
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM restaurants")
        ).scalar_one() == 120
    engine.dispose()


def test_0007_downgrade_refuses_to_drop_catalog_data(tmp_path, monkeypatch):
    database_path = tmp_path / "downgrade.sqlite3"
    monkeypatch.setenv("ORDEXA_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    config = _alembic_config()
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")

    with pytest.raises(RuntimeError, match="forward-only"):
        command.downgrade(config, "0006_pending_cancellation_confirmations")

    with engine.connect() as connection:
        assert connection.execute(
            sa.text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "0007_restaurant_catalog"
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM restaurants")
        ).scalar_one() == 120
    engine.dispose()
