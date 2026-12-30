"""Add platform Super Admin scope and company address fields.

Revision ID: 91c2d4e7f6a8
Revises: 8b3d0e5f2c91
"""

from alembic import op
import sqlalchemy as sa

revision = "91c2d4e7f6a8"
down_revision = "8b3d0e5f2c91"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table("roles") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table("user_roles") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table("companies") as batch:
        batch.add_column(sa.Column("address", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("postal_code", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("city", sa.String(length=120), nullable=True))


def downgrade():
    bind = op.get_bind()
    global_counts = (
        bind.execute(
            sa.text(
                "SELECT "
                "(SELECT COUNT(*) FROM users WHERE company_id IS NULL) AS users_without_company, "
                "(SELECT COUNT(*) FROM roles WHERE company_id IS NULL) AS global_roles, "
                "(SELECT COUNT(*) FROM user_roles WHERE company_id IS NULL) AS global_links"
            )
        )
        .mappings()
        .one()
    )
    if any(global_counts.values()):
        raise RuntimeError(
            "Nie można cofnąć migracji: istnieją konta, role lub powiązania platformowe. "
            "Najpierw usuń je świadomie poza migracją."
        )
    address_values = bind.scalar(
        sa.text(
            "SELECT COUNT(*) FROM companies "
            "WHERE address IS NOT NULL OR postal_code IS NOT NULL OR city IS NOT NULL"
        )
    )
    if address_values:
        raise RuntimeError("Nie można cofnąć migracji bez utraty zapisanych danych adresowych.")
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("city")
        batch.drop_column("postal_code")
        batch.drop_column("address")
    with op.batch_alter_table("user_roles") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("roles") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("users") as batch:
        batch.alter_column("company_id", existing_type=sa.Integer(), nullable=False)
