"""Add direct user permission grants and seed the stable RBAC catalog.

Revision ID: a2c3d4e5f6b7
Revises: 91c2d4e7f6a8
"""

import uuid
from datetime import datetime

from alembic import op
import sqlalchemy as sa

revision = "a2c3d4e5f6b7"
down_revision = "91c2d4e7f6a8"
branch_labels = None
depends_on = None

PERMISSIONS = (
    "dashboard.read",
    "customers.read",
    "customers.create",
    "customers.update",
    "customers.delete",
    "devices.read",
    "devices.create",
    "devices.update",
    "devices.delete",
    "orders.read",
    "orders.create",
    "orders.update",
    "orders.delete",
    "orders.status.change",
    "orders.cost.read",
    "orders.pdf.generate",
    "estimates.read",
    "estimates.create",
    "estimates.update",
    "estimates.send",
    "inventory.read",
    "inventory.adjust",
    "inventory.products.manage",
    "inventory.categories.manage",
    "inventory.suppliers.manage",
    "goods_receipts.read",
    "goods_receipts.create",
    "goods_receipts.update",
    "goods_receipts.post",
    "stock_issues.read",
    "stock_issues.create",
    "stock_issues.update",
    "stock_issues.post",
    "opening_balance.read",
    "opening_balance.create",
    "opening_balance.post",
    "part_demands.read",
    "part_demands.create",
    "part_demands.update",
    "part_demands.manage",
    "purchase_orders.read",
    "purchase_orders.create",
    "purchase_orders.update",
    "purchase_orders.post",
    "purchase_orders.cancel",
    "reports.view",
    "settings.company.read",
    "settings.company.update",
    "settings.vat.manage",
    "settings.numbering.manage",
    "settings.notifications.manage",
    "settings.workflow.manage",
    "users.read",
    "users.create",
    "users.update",
    "users.deactivate",
    "users.permissions.manage",
    "technician_tasks.read",
    "technician_tasks.create",
    "technician_tasks.update",
    "technician_tasks.delete",
    "order_photos.read",
    "order_photos.upload",
    "order_photos.delete",
    "order_photos.annotate",
)

LEGACY_ROLE_PERMISSION_MAP = {
    "kierownik": {
        "dashboard.read",
        "customers.read",
        "devices.read",
        "orders.read",
        "orders.update",
        "orders.status.change",
        "orders.cost.read",
        "orders.pdf.generate",
        "estimates.read",
        "inventory.read",
        "part_demands.read",
        "purchase_orders.read",
        "technician_tasks.read",
    },
    "mechanik": {
        "dashboard.read",
        "customers.read",
        "devices.read",
        "orders.read",
        "orders.update",
        "orders.pdf.generate",
        "estimates.read",
        "technician_tasks.read",
        "technician_tasks.update",
        "order_photos.read",
        "order_photos.upload",
        "order_photos.annotate",
    },
    "technik": {
        "dashboard.read",
        "customers.read",
        "devices.read",
        "orders.read",
        "orders.update",
        "orders.pdf.generate",
        "estimates.read",
        "technician_tasks.read",
        "technician_tasks.update",
        "order_photos.read",
        "order_photos.upload",
        "order_photos.annotate",
    },
    "technician": {
        "dashboard.read",
        "customers.read",
        "devices.read",
        "orders.read",
        "orders.update",
        "orders.pdf.generate",
        "estimates.read",
        "technician_tasks.read",
        "technician_tasks.update",
        "order_photos.read",
        "order_photos.upload",
        "order_photos.annotate",
    },
    "magazynier": {
        "dashboard.read",
        "inventory.read",
        "inventory.adjust",
        "inventory.products.manage",
        "inventory.categories.manage",
        "inventory.suppliers.manage",
        "goods_receipts.read",
        "goods_receipts.create",
        "goods_receipts.update",
        "goods_receipts.post",
        "stock_issues.read",
        "stock_issues.create",
        "stock_issues.update",
        "stock_issues.post",
        "opening_balance.read",
        "opening_balance.create",
        "opening_balance.post",
        "part_demands.read",
        "part_demands.create",
        "part_demands.update",
        "part_demands.manage",
        "purchase_orders.read",
        "purchase_orders.create",
        "purchase_orders.update",
        "purchase_orders.post",
    },
    "magazyn": {
        "dashboard.read",
        "inventory.read",
        "inventory.adjust",
        "inventory.products.manage",
        "inventory.categories.manage",
        "inventory.suppliers.manage",
        "goods_receipts.read",
        "goods_receipts.create",
        "goods_receipts.update",
        "goods_receipts.post",
        "stock_issues.read",
        "stock_issues.create",
        "stock_issues.update",
        "stock_issues.post",
        "opening_balance.read",
        "opening_balance.create",
        "opening_balance.post",
        "part_demands.read",
        "part_demands.create",
        "part_demands.update",
        "part_demands.manage",
        "purchase_orders.read",
        "purchase_orders.create",
        "purchase_orders.update",
        "purchase_orders.post",
    },
    "warehouse": {
        "dashboard.read",
        "inventory.read",
        "inventory.adjust",
        "inventory.products.manage",
        "goods_receipts.read",
        "goods_receipts.post",
        "stock_issues.read",
        "stock_issues.create",
        "stock_issues.post",
        "part_demands.read",
        "part_demands.manage",
        "purchase_orders.read",
    },
    "zakupy": {
        "dashboard.read",
        "inventory.read",
        "part_demands.read",
        "part_demands.manage",
        "purchase_orders.read",
        "purchase_orders.create",
        "purchase_orders.update",
        "purchase_orders.post",
    },
}


def _audit_defaults() -> dict:
    now = datetime.utcnow()
    return {
        "uuid": str(uuid.uuid4()),
        "created_at": now,
        "updated_at": now,
        "created_by": None,
        "updated_by": None,
        "deleted_at": None,
        "deleted_by": None,
        "is_active": True,
        "version": 1,
    }


def upgrade():
    op.create_table(
        "user_permissions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("uuid", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"]),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"]),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "permission_id", "company_id", name="uq_user_permissions_scope"
        ),
        sa.UniqueConstraint("uuid"),
    )
    op.create_index(
        "ix_user_permissions_user_company",
        "user_permissions",
        ["user_id", "company_id"],
        unique=False,
    )

    bind = op.get_bind()
    companies = bind.execute(
        sa.text("SELECT id FROM companies WHERE deleted_at IS NULL")
    ).fetchall()
    for (company_id,) in companies:
        existing = {
            row.name: row.id
            for row in bind.execute(
                sa.text("SELECT id, name FROM permissions WHERE company_id=:company_id"),
                {"company_id": company_id},
            )
        }
        for code in PERMISSIONS:
            if code in existing:
                continue
            values = {
                **_audit_defaults(),
                "name": code,
                "description": code,
                "company_id": company_id,
                "branch_id": None,
            }
            result = bind.execute(
                sa.text(
                    "INSERT INTO permissions "
                    "(name, description, company_id, branch_id, uuid, created_at, updated_at, created_by, updated_by, deleted_at, deleted_by, is_active, version) "
                    "VALUES (:name, :description, :company_id, :branch_id, :uuid, :created_at, :updated_at, :created_by, :updated_by, :deleted_at, :deleted_by, :is_active, :version)"
                ),
                values,
            )
            existing[code] = result.inserted_primary_key[0]

        admin_role_ids = (
            bind.execute(
                sa.text(
                    "SELECT id FROM roles WHERE company_id=:company_id AND LOWER(name) IN "
                    "('administrator','admin','owner','właściciel','właściciel firmy')"
                ),
                {"company_id": company_id},
            )
            .scalars()
            .all()
        )
        for role_id in admin_role_ids:
            for permission_id in existing.values():
                bind.execute(
                    sa.text(
                        "INSERT INTO role_permissions "
                        "(role_id, permission_id, company_id, branch_id, uuid, created_at, updated_at, created_by, updated_by, deleted_at, deleted_by, is_active, version) "
                        "SELECT :role_id, :permission_id, :company_id, NULL, :uuid, :created_at, :updated_at, NULL, NULL, NULL, NULL, 1, 1 "
                        "WHERE NOT EXISTS (SELECT 1 FROM role_permissions WHERE role_id=:role_id AND permission_id=:permission_id)"
                    ),
                    {
                        "role_id": role_id,
                        "permission_id": permission_id,
                        "company_id": company_id,
                        **{
                            k: v
                            for k, v in _audit_defaults().items()
                            if k in {"uuid", "created_at", "updated_at"}
                        },
                    },
                )

        legacy_roles = bind.execute(
            sa.text("SELECT id, LOWER(name) AS role_name FROM roles WHERE company_id=:company_id"),
            {"company_id": company_id},
        ).mappings()
        for legacy_role in legacy_roles:
            codes = LEGACY_ROLE_PERMISSION_MAP.get(legacy_role["role_name"], set())
            for code in codes:
                permission_id = existing.get(code)
                if permission_id is None:
                    continue
                defaults = {
                    k: v
                    for k, v in _audit_defaults().items()
                    if k in {"uuid", "created_at", "updated_at"}
                }
                bind.execute(
                    sa.text(
                        "INSERT INTO role_permissions "
                        "(role_id, permission_id, company_id, branch_id, uuid, created_at, updated_at, created_by, updated_by, deleted_at, deleted_by, is_active, version) "
                        "SELECT :role_id, :permission_id, :company_id, NULL, :uuid, :created_at, :updated_at, NULL, NULL, NULL, NULL, 1, 1 "
                        "WHERE NOT EXISTS (SELECT 1 FROM role_permissions WHERE role_id=:role_id AND permission_id=:permission_id)"
                    ),
                    {
                        "role_id": legacy_role["id"],
                        "permission_id": permission_id,
                        "company_id": company_id,
                        **defaults,
                    },
                )

        user_role = bind.scalar(
            sa.text(
                "SELECT id FROM roles WHERE company_id=:company_id AND LOWER(name) IN ('użytkownik','user') LIMIT 1"
            ),
            {"company_id": company_id},
        )
        if user_role is None:
            bind.execute(
                sa.text(
                    "INSERT INTO roles (name, description, company_id, branch_id, uuid, created_at, updated_at, created_by, updated_by, deleted_at, deleted_by, is_active, version) "
                    "VALUES ('Użytkownik', 'Użytkownik firmy bez domyślnych uprawnień', :company_id, NULL, :uuid, :created_at, :updated_at, NULL, NULL, NULL, NULL, 1, 1)"
                ),
                {
                    "company_id": company_id,
                    **{
                        k: v
                        for k, v in _audit_defaults().items()
                        if k in {"uuid", "created_at", "updated_at"}
                    },
                },
            )


def downgrade():
    bind = op.get_bind()
    grants = bind.scalar(sa.text("SELECT COUNT(*) FROM user_permissions"))
    if grants:
        raise RuntimeError(
            "Nie można usunąć tabeli user_permissions bez utraty przyznanych uprawnień."
        )
    op.drop_index("ix_user_permissions_user_company", table_name="user_permissions")
    op.drop_table("user_permissions")
