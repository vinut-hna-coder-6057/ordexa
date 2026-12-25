"""Constrain persisted order statuses to supported lifecycle states."""

import sqlalchemy as sa
from alembic import op


revision = "0002_order_status_constraint"
down_revision = "0001_users_carts_orders"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("orders") as batch_op:
        batch_op.create_check_constraint(
            "ck_orders_status",
            "status IN ('placed', 'accepted', 'preparing', 'out_for_delivery', 'delivered', 'cancelled')",
        )


def downgrade():
    with op.batch_alter_table("orders") as batch_op:
        batch_op.drop_constraint("ck_orders_status", type_="check")
