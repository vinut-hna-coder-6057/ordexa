"""Add shared fixed-window rate limits for evaluation-token issuance.

Revision ID: 0005_evaluation_token_rate_limit
Revises: 0004_secure_order_approval
"""
from alembic import op
import sqlalchemy as sa


revision = "0005_evaluation_token_rate_limit"
down_revision = "0004_secure_order_approval"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evaluation_token_rate_limits",
        sa.Column("key_hash", sa.String(length=64), primary_key=True),
        sa.Column("window_start", sa.Integer(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_evaluation_token_rate_limit_window",
        "evaluation_token_rate_limits",
        ["window_start"],
    )


def downgrade():
    op.drop_index(
        "ix_evaluation_token_rate_limit_window",
        table_name="evaluation_token_rate_limits",
    )
    op.drop_table("evaluation_token_rate_limits")
