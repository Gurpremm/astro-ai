"""Add OTP columns to magic_links and waitlist_signups table.

Revision ID: 0002_hardening_otp_waitlist
Revises: 0001_initial_schema
Create Date: 2026-12-21
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_hardening_otp_waitlist"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("magic_links") as batch_op:
        batch_op.add_column(sa.Column("otp_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("otp_attempts", sa.Integer(), nullable=False, server_default="0")
        )

    op.create_table(
        "waitlist_signups",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_hash", sa.String(length=64), nullable=False),
        sa.Column("product_code", sa.String(length=32), nullable=False),
        sa.Column("billing_country", sa.String(length=8), nullable=False),
        sa.Column("source_route", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", "product_code", name="uq_waitlist_email_product"),
    )
    op.create_index("ix_waitlist_signups_email", "waitlist_signups", ["email"])
    op.create_index("ix_waitlist_signups_email_hash", "waitlist_signups", ["email_hash"])


def downgrade() -> None:
    op.drop_index("ix_waitlist_signups_email_hash", table_name="waitlist_signups")
    op.drop_index("ix_waitlist_signups_email", table_name="waitlist_signups")
    op.drop_table("waitlist_signups")

    with op.batch_alter_table("magic_links") as batch_op:
        batch_op.drop_column("otp_attempts")
        batch_op.drop_column("otp_hash")
