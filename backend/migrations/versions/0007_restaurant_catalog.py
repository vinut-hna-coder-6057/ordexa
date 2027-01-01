"""Move the bundled restaurant catalog into Commerce persistence.

Revision ID: 0007_restaurant_catalog
Revises: 0006_pending_cancellation_confirmations
"""
import json
import math
from pathlib import Path

from alembic import op
import sqlalchemy as sa


revision = "0007_restaurant_catalog"
down_revision = "0006_pending_cancellation_confirmations"
branch_labels = None
depends_on = None

EXPECTED_RESTAURANT_COUNT = 120
RESTAURANT_STRING_LENGTHS = {
    "id": 100,
    "name": 200,
    "city": 100,
    "cuisine": 100,
    "description": 500,
    "open_hours": 100,
}
RESTAURANT_FIELDS = (
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
)

restaurant_table = sa.table(
    "restaurants",
    sa.column("id", sa.String(length=100)),
    sa.column("name", sa.String(length=200)),
    sa.column("city", sa.String(length=100)),
    sa.column("cuisine", sa.String(length=100)),
    sa.column("description", sa.String(length=500)),
    sa.column("lat", sa.Double()),
    sa.column("lng", sa.Double()),
    sa.column("rating", sa.Double()),
    sa.column("open_hours", sa.String(length=100)),
    sa.column("is_open", sa.Boolean()),
    sa.column("price_band", sa.Integer()),
)


def _validate_catalog(records, source_path):
    if not isinstance(records, list) or len(records) != EXPECTED_RESTAURANT_COUNT:
        actual = len(records) if isinstance(records, list) else "not a list"
        raise RuntimeError(
            f"Restaurant catalog {source_path} must contain exactly "
            f"{EXPECTED_RESTAURANT_COUNT} records; found {actual}."
        )

    validated = []
    seen_ids = set()
    string_fields = set(RESTAURANT_STRING_LENGTHS)
    numeric_fields = ("lat", "lng", "rating")
    for row_number, record in enumerate(records, start=1):
        if not isinstance(record, dict) or set(record) != set(RESTAURANT_FIELDS):
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has missing or unexpected fields."
            )

        for field in string_fields:
            value = record[field]
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > RESTAURANT_STRING_LENGTHS[field]
            ):
                raise RuntimeError(
                    f"Restaurant catalog {source_path} record {row_number} "
                    f"has an invalid {field}."
                )

        restaurant_id = record["id"]
        if restaurant_id in seen_ids:
            raise RuntimeError(
                f"Restaurant catalog {source_path} contains duplicate ID "
                f"{restaurant_id!r}."
            )
        seen_ids.add(restaurant_id)

        for field in numeric_fields:
            value = record[field]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise RuntimeError(
                    f"Restaurant catalog {source_path} record {row_number} "
                    f"has an invalid {field}."
                )
        if not -90 <= record["lat"] <= 90:
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has latitude outside [-90, 90]."
            )
        if not -180 <= record["lng"] <= 180:
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has longitude outside [-180, 180]."
            )
        if not 0 <= record["rating"] <= 5:
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has rating outside [0, 5]."
            )
        if not isinstance(record["is_open"], bool):
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has an invalid is_open value."
            )
        if (
            isinstance(record["price_band"], bool)
            or not isinstance(record["price_band"], int)
            or not 1 <= record["price_band"] <= 4
        ):
            raise RuntimeError(
                f"Restaurant catalog {source_path} record {row_number} "
                "has an invalid price_band."
            )

        validated.append({field: record[field] for field in RESTAURANT_FIELDS})
    return validated


def _load_catalog(source_path=None):
    if source_path is None:
        source_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "0007_restaurant_catalog.json"
        )
    source_path = Path(source_path)
    try:
        content = source_path.read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(
            f"Could not read migration restaurant catalog: {source_path}"
        ) from error
    try:
        records = json.loads(content)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Migration restaurant catalog is not valid JSON: {source_path}"
        ) from error
    return _validate_catalog(records, source_path)


def _create_restaurants_table():
    op.create_table(
        "restaurants",
        sa.Column("id", sa.String(length=100), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("cuisine", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("lat", sa.Double(), nullable=False),
        sa.Column("lng", sa.Double(), nullable=False),
        sa.Column("rating", sa.Double(), nullable=False),
        sa.Column("open_hours", sa.String(length=100), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("price_band", sa.Integer(), nullable=False),
    )


def _validate_existing_table(bind):
    inspector = sa.inspect(bind)
    columns = inspector.get_columns("restaurants")
    column_names = {column["name"] for column in columns}
    if column_names != set(RESTAURANT_FIELDS):
        raise RuntimeError(
            "The existing restaurants table has an unexpected schema; "
            "migration 0007 will not modify it."
        )
    primary_key = inspector.get_pk_constraint("restaurants").get("constrained_columns")
    if primary_key != ["id"]:
        raise RuntimeError(
            "The existing restaurants table does not have the expected ID "
            "primary key; migration 0007 will not modify it."
        )


def _row_matches(existing, expected):
    for field in RESTAURANT_FIELDS:
        if field in {"lat", "lng", "rating"}:
            if existing[field] is None or float(existing[field]) != float(expected[field]):
                return False
        elif field == "is_open":
            if bool(existing[field]) is not expected[field]:
                return False
        elif existing[field] != expected[field]:
            return False
    return True


def upgrade():
    records = _load_catalog()
    if op.get_context().as_sql:
        _create_restaurants_table()
        op.bulk_insert(restaurant_table, records, multiinsert=False)
        return

    bind = op.get_bind()
    if not sa.inspect(bind).has_table("restaurants"):
        _create_restaurants_table()
    _validate_existing_table(bind)

    expected_by_id = {record["id"]: record for record in records}
    existing_rows = {
        row["id"]: dict(row)
        for row in bind.execute(sa.select(restaurant_table)).mappings()
    }
    unexpected_ids = set(existing_rows) - set(expected_by_id)
    if unexpected_ids:
        raise RuntimeError(
            "The existing restaurants table contains IDs not present in the "
            "0007 catalog; migration will not overwrite or delete them."
        )

    missing_rows = []
    for record in records:
        existing = existing_rows.get(record["id"])
        if existing is None:
            missing_rows.append(record)
        elif not _row_matches(existing, record):
            raise RuntimeError(
                f"Existing restaurant {record['id']} differs from the 0007 "
                "catalog; migration will not overwrite it."
            )

    if missing_rows:
        bind.execute(restaurant_table.insert(), missing_rows)

    inserted_count = bind.execute(
        sa.select(sa.func.count()).select_from(restaurant_table)
    ).scalar_one()
    if inserted_count != EXPECTED_RESTAURANT_COUNT:
        raise RuntimeError(
            "Restaurant catalog seeding did not produce the expected "
            f"{EXPECTED_RESTAURANT_COUNT} records; found {inserted_count}."
        )


def downgrade():
    raise RuntimeError(
        "Migration 0007 is forward-only. Downgrading would delete the "
        "restaurant catalog; restore a backup manually if removal is required."
    )
