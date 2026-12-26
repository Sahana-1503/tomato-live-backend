"""initial schema baseline

Revision ID: 6b53dc51a03b
Revises:
"""

from alembic import op
import sqlalchemy as sa


# Revision identifiers used by Alembic
revision = "6b53dc51a03b"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    # ==================================
    # 1. CREATE USERS TABLE
    # ==================================

    op.create_table(
        "users",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "email",
            sa.String(length=255),
            nullable=False
        ),

        sa.Column(
            "password_hash",
            sa.String(length=255),
            nullable=False
        ),

        sa.Column(
            "role",
            sa.String(length=30),
            nullable=False
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("email")
    )


    # ==================================
    # 2. CREATE RIDERS TABLE
    # ==================================

    op.create_table(
        "riders",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "capacity",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "is_available",
            sa.Boolean(),
            nullable=False
        ),

        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"]
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint("user_id")
    )


    # ==================================
    # 3. CREATE ORDERS TABLE
    # ==================================

    op.create_table(
        "orders",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "customer_id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "rider_id",
            sa.Integer(),
            nullable=True
        ),

        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["users.id"]
        ),

        sa.ForeignKeyConstraint(
            ["rider_id"],
            ["riders.id"]
        ),

        sa.PrimaryKeyConstraint("id")
    )


def downgrade() -> None:

    # Delete tables in reverse dependency order

    op.drop_table("orders")

    op.drop_table("riders")

    op.drop_table("users")