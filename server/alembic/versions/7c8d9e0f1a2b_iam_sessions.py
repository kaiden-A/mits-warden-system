"""IAM sessions and Zitadel identity projection

Revision ID: 7c8d9e0f1a2b
Revises: 6b7c8d9e0f1a
Create Date: 2026-12-09
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7c8d9e0f1a2b"
down_revision: Union[str, None] = "6b7c8d9e0f1a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- identity projection -------------------------------------------------
    op.add_column(
        "users",
        sa.Column("zitadel_sub", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "roles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=True),
    )
    op.create_index(
        "ix_users_zitadel_sub",
        "users",
        ["zitadel_sub"],
        unique=True,
    )

    # The new flow never writes a password. Keep the old column nullable for
    # one release so a rollback to the previous build can still run.
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=True,
    )
    op.alter_column(
        "users",
        "must_change_password",
        existing_type=sa.Boolean(),
        server_default=sa.false(),
        existing_nullable=False,
    )

    # --- server-side sessions ------------------------------------------------
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.String(length=64), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(length=400), nullable=True),
        sa.Column("ip", sa.String(length=64), nullable=True),
        sa.Column("idp_access_token_enc", sa.Text(), nullable=True),
        sa.Column("idp_refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("idp_access_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idp_scope", sa.String(length=500), nullable=True),
        sa.Column(
            "iam_capabilities",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("iam_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("idx_sessions_user", "sessions", ["user_id"])
    op.create_index("idx_sessions_expires", "sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_index("idx_sessions_expires", table_name="sessions")
    op.drop_index("idx_sessions_user", table_name="sessions")
    op.drop_table("sessions")

    op.alter_column(
        "users",
        "must_change_password",
        existing_type=sa.Boolean(),
        server_default=None,
        existing_nullable=False,
    )
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=False,
    )

    op.drop_index("ix_users_zitadel_sub", table_name="users")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "roles")
    op.drop_column("users", "zitadel_sub")
