"""Security helpers for tenant-scoped routes and audit events."""

from __future__ import annotations

from typing import Any

from flask import abort
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.role import Role
from app.models.user_role import UserRole

SUPER_ADMIN_ROLE_NAME = "Super Admin"


class SecurityPolicy:
    """Backward-compatible placeholder for future authorization policy work."""

    def authorize(self, user, action: str) -> bool:
        return False


def is_super_admin(actor: Any) -> bool:
    """Return True only for an active global role linked to a platform account."""

    user_id = getattr(actor, "id", None)
    company_id = getattr(actor, "company_id", None)
    if user_id is None or company_id is not None:
        return False
    try:
        inspector = inspect(db.session.connection())
        if not inspector.has_table("roles") or not inspector.has_table("user_roles"):
            return False
        return (
            db.session.scalar(
                select(Role.id)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user_id)
                .where(UserRole.company_id.is_(None))
                .where(Role.company_id.is_(None), Role.is_active.is_(True))
                .where(func.lower(Role.name) == SUPER_ADMIN_ROLE_NAME.lower())
                .limit(1)
            )
            is not None
        )
    except SQLAlchemyError:
        return False


def require_super_admin(actor: Any) -> None:
    if not is_super_admin(actor):
        abort(403)


def current_company_id(actor: Any) -> int:
    """Return the authenticated actor's company id or fail closed."""

    company_id = getattr(actor, "company_id", None)
    if company_id is None:
        abort(403)
    return int(company_id)


def current_branch_id(actor: Any) -> int | None:
    branch_id = getattr(actor, "branch_id", None)
    return int(branch_id) if branch_id is not None else None


def current_user_id(actor: Any) -> int | None:
    user_id = getattr(actor, "id", None)
    return int(user_id) if user_id is not None else None


def record_audit_event(
    *,
    action: str,
    actor: Any = None,
    company_id: int | None = None,
    object_type: str | None = None,
    object_id: Any = None,
    description: str | None = None,
    ip_address: str | None = None,
) -> bool:
    """Add an audit row when the table exists; callers control the transaction."""

    try:
        if not inspect(db.session.connection()).has_table(AuditLog.__tablename__):
            return False
        actor_id = getattr(actor, "id", None)
        row = AuditLog(
            user_id=actor_id,
            company_id=company_id if company_id is not None else getattr(actor, "company_id", None),
            action=action,
            object_type=object_type,
            object_id=str(object_id) if object_id is not None else None,
            description=description,
            ip_address=ip_address,
            created_by=actor_id,
            updated_by=actor_id,
        )
        db.session.add(row)
        return True
    except SQLAlchemyError:
        raise
