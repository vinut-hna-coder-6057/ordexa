from alembic import command
from alembic.config import Config
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect
from pathlib import Path


def test_fresh_sqlite_migration_schema_and_idempotent_head(tmp_path, monkeypatch):
    database_path = tmp_path / "migration.sqlite3"
    monkeypatch.setenv("ORDEXA_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    config = Config()
    config.set_main_option(
        "script_location",
        str((Path(__file__).resolve().parents[1] / "migrations").resolve()),
    )

    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    schema = inspect(engine)
    expected = {
        "users", "user_profiles", "carts", "cart_items", "orders",
        "order_items", "pending_order_confirmations", "alembic_version",
        "evaluation_token_rate_limits", "pending_cancellation_confirmations",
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
        ).scalar_one() == "0006_pending_cancellation_confirmations"
    assert any(
        index["name"] == "ix_evaluation_token_rate_limit_window"
        for index in schema.get_indexes("evaluation_token_rate_limits")
    )
    engine.dispose()
