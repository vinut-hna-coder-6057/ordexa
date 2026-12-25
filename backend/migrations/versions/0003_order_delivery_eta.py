"""Persist delivery ETA details captured by order preview."""

import sqlalchemy as sa
from alembic import op


revision = "0003_order_delivery_eta"
down_revision = "0002_order_status_constraint"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("orders", "pending_order_confirmations"):
        op.add_column(table, sa.Column("prep_minutes", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("travel_minutes", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("eta_minutes", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("distance_km", sa.Numeric(10, 2), nullable=True))
        op.add_column(table, sa.Column("eta_unavailable_reason", sa.String(300), nullable=True))


def downgrade():
    for table in ("pending_order_confirmations", "orders"):
        op.drop_column(table, "eta_unavailable_reason")
        op.drop_column(table, "distance_km")
        op.drop_column(table, "eta_minutes")
        op.drop_column(table, "travel_minutes")
        op.drop_column(table, "prep_minutes")
