from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import abort, current_app, request
from flask_login import current_user
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import is_super_admin
from app.extensions import db
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user_permission import UserPermission
from app.models.user_role import UserRole
from app.settings.access import has_company_admin_role

from .endpoint_permissions import (
    ENDPOINT_MODULES,
    ENDPOINT_PERMISSIONS,
    PUBLIC_OR_SPECIAL_ENDPOINTS,
    RBAC_COMPANY_BLUEPRINTS,
)


def _tables_available() -> bool:
    inspector = inspect(db.session.connection())
    return all(
        inspector.has_table(name)
        for name in ("permissions", "roles", "user_roles", "role_permissions", "user_permissions")
    )


def has_permission(actor: Any, permission_code: str, company_id: int | None = None) -> bool:
    """Check one stable company permission, or no global permission for Super Admin."""

    if not getattr(actor, "is_authenticated", True):
        return False
    if not getattr(actor, "is_active", False) or getattr(actor, "deleted_at", None) is not None:
        return False
    actual_company_id = getattr(actor, "company_id", None)
    if is_super_admin(actor) or actual_company_id is None:
        return False
    scope_id = actual_company_id if company_id is None else company_id
    if scope_id != actual_company_id:
        return False
    company = getattr(actor, "company", None)
    if company is None or not company.is_active or company.deleted_at is not None:
        return False
    if has_company_admin_role(actor, scope_id):
        return True

    try:
        if not _tables_available():
            return False
        role_grant = db.session.scalar(
            select(RolePermission.permission_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == actor.id)
            .where(UserRole.company_id == scope_id)
            .where(Role.company_id == scope_id, Role.is_active.is_(True))
            .where(RolePermission.company_id == scope_id, RolePermission.is_active.is_(True))
            .where(Permission.company_id == scope_id, Permission.is_active.is_(True))
            .where(Permission.name == permission_code)
            .limit(1)
        )
        if role_grant is not None:
            return True
        direct_grant = db.session.scalar(
            select(UserPermission.id)
            .join(Permission, Permission.id == UserPermission.permission_id)
            .where(UserPermission.user_id == actor.id)
            .where(UserPermission.company_id == scope_id, UserPermission.is_active.is_(True))
            .where(Permission.company_id == scope_id, Permission.is_active.is_(True))
            .where(Permission.name == permission_code)
            .limit(1)
        )
        return direct_grant is not None
    except SQLAlchemyError:
        return False


def module_access_allowed(permission_code: str, company_id: int) -> bool:
    """Require every module assigned to the endpoint or supplied fallback prefix."""

    required = ENDPOINT_MODULES.get(request.endpoint) if request else None
    if not required:
        prefix_map = {
            "customers": "ORDERS",
            "devices": "ORDERS",
            "orders": "ORDERS",
            "estimates": "ESTIMATES",
            "inventory": "INVENTORY",
            "goods_receipts": "INVENTORY",
            "stock_issues": "INVENTORY",
            "opening_balance": "INVENTORY",
            "part_demands": "INVENTORY",
            "purchase_orders": "INVENTORY",
            "order_photos": "ORDERS",
            "technician_tasks": "ORDERS",
        }
        mapped = prefix_map.get(permission_code.split(".", 1)[0])
        required = frozenset({mapped}) if mapped else frozenset()
    from app.modules import company_module_service

    return all(company_module_service.is_enabled(company_id, code) for code in required)


def require_module_access(company_id: int, *module_codes: str) -> None:
    """Fail closed for operation-dependent module requirements."""

    from app.modules import company_module_service

    if any(not company_module_service.is_enabled(company_id, code) for code in module_codes):
        abort(403)


def permission_required(permission_code: str) -> Callable:
    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def guarded(*args, **kwargs):
            company_id = getattr(current_user, "company_id", None)
            if company_id is None or not has_permission(current_user, permission_code, company_id):
                abort(403)
            if not module_access_allowed(permission_code, company_id):
                abort(403)
            return view(*args, **kwargs)

        return guarded

    return decorator


def register_rbac_guard(app) -> None:
    @app.before_request
    def enforce_endpoint_permission():
        if request.endpoint is None or request.endpoint in PUBLIC_OR_SPECIAL_ENDPOINTS:
            return None
        if request.blueprint == "platform_admin" or not current_user.is_authenticated:
            return None
        if request.blueprint not in RBAC_COMPANY_BLUEPRINTS and request.endpoint != "dashboard":
            return None
        permission_code = ENDPOINT_PERMISSIONS.get(request.endpoint)
        if permission_code is None:
            app.logger.error("RBAC permission map missing for endpoint %s", request.endpoint)
            abort(403)
        if not app.config.get("RBAC_ENFORCE", True):
            return None
        company_id = getattr(current_user, "company_id", None)
        if company_id is None or not has_permission(current_user, permission_code, company_id):
            abort(403)
        if not module_access_allowed(permission_code, company_id):
            abort(403)
        return None
