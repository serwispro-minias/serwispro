"""Add persistent per-company module activation.

Revision ID: b3d4e5f6a7c8
Revises: a2c3d4e5f6b7
"""

from alembic import op
import sqlalchemy as sa

revision = "b3d4e5f6a7c8"
down_revision = "a2c3d4e5f6b7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "company_modules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("module_code", sa.String(length=32), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("enabled_at", sa.DateTime(), nullable=True),
        sa.Column("disabled_at", sa.DateTime(), nullable=True),
        sa.Column("changed_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "module_code", name="uq_company_modules_company_code"),
    )
    op.create_index(
        "ix_company_modules_company_id", "company_modules", ["company_id"], unique=False
    )
    op.create_index(
        "ix_company_modules_module_code", "company_modules", ["module_code"], unique=False
    )


def downgrade():
    bind = op.get_bind()
    rows = bind.scalar(sa.text("SELECT COUNT(*) FROM company_modules"))
    if rows:
        raise RuntimeError(
            "Nie można usunąć company_modules bez utraty historii aktywacji modułów."
        )
    op.drop_index("ix_company_modules_module_code", table_name="company_modules")
    op.drop_index("ix_company_modules_company_id", table_name="company_modules")
    op.drop_table("company_modules")
