"""Persist explicit preview approvals and exact-total acknowledgements.

Revision ID: 0004_secure_order_approval
Revises: 0003_order_delivery_eta
"""
from alembic import op
import sqlalchemy as sa


revision = "0004_secure_order_approval"
down_revision = "0003_order_delivery_eta"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "pending_order_confirmations",
        sa.Column("profile_snapshot", sa.JSON(), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("approval_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("budget_acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("budget_acknowledged_total", sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("large_order_acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "pending_order_confirmations",
        sa.Column("large_order_acknowledged_total", sa.Numeric(12, 2), nullable=True),
    )


def downgrade():
    raise RuntimeError(
        "This security migration is forward-only; preserve approval audit state."
    )
