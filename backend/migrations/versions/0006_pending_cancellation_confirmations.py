"""Add persistent pending cancellation confirmations.

Revision ID: 0006_pending_cancellation_confirmations
Revises: 0005_evaluation_token_rate_limit
"""
from alembic import op
import sqlalchemy as sa


revision = "0006_pending_cancellation_confirmations"
down_revision = "0005_evaluation_token_rate_limit"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pending_cancellation_confirmations",
        sa.Column("confirmation_id", sa.String(length=100), primary_key=True),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=80), nullable=False),
        sa.Column("order_status", sa.String(length=30), nullable=False),
        sa.Column("order_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.order_id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_pending_cancellation_confirmations_user_id",
        "pending_cancellation_confirmations",
        ["user_id"],
    )
    op.create_index(
        "ix_pending_cancellation_confirmations_order_id",
        "pending_cancellation_confirmations",
        ["order_id"],
    )
    op.create_index(
        "ix_pending_cancellation_confirmations_expires_at",
        "pending_cancellation_confirmations",
        ["expires_at"],
    )


def downgrade():
    op.drop_index(
        "ix_pending_cancellation_confirmations_expires_at",
        table_name="pending_cancellation_confirmations",
    )
    op.drop_index(
        "ix_pending_cancellation_confirmations_order_id",
        table_name="pending_cancellation_confirmations",
    )
    op.drop_index(
        "ix_pending_cancellation_confirmations_user_id",
        table_name="pending_cancellation_confirmations",
    )
    op.drop_table("pending_cancellation_confirmations")
