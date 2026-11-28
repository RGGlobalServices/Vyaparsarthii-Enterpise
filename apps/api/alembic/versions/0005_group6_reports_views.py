"""Group 6 reporting support.

Dashboard and report figures are computed by queries, so no views are needed. This revision adds the
partial / composite indexes those queries filter on.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_report_bills_completed", "bills", ["shop_id", "billed_at"], "status = 'completed'"),
    ("ix_report_purchases_active", "purchases", ["shop_id", "bill_date"], "status = 'active'"),
    ("ix_report_purchase_payments", "purchase_payments", ["shop_id", "paid_at"], None),
    ("ix_report_salary_paid", "salary_records", ["shop_id", "paid_at"], "status = 'paid'"),
]


def upgrade() -> None:
    for name, table, columns, where in INDEXES:
        op.create_index(name, table, columns, postgresql_where=sa.text(where) if where else None)


def downgrade() -> None:
    for name, table, _, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
