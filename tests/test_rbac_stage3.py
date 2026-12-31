from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.company_module import CompanyModule
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.user import User
from app.models.user_permission import UserPermission
from app.models.user_role import UserRole
from app.models.vat_rate import VatRate
from app.rbac.permissions import PERMISSION_CATALOG


@pytest.fixture()
def rbac_schema(app):
    app.config["RBAC_ENFORCE"] = True
    with app.app_context():
        db.Model.metadata.create_all(
            bind=db.engine,
            tables=[
                Role.__table__,
                Permission.__table__,
                UserRole.__table__,
                RolePermission.__table__,
                UserPermission.__table__,
                AuditLog.__table__,
                CompanyModule.__table__,
                VatRate.__table__,
            ],
        )
    yield
    with app.app_context():
        db.session.remove()
        db.Model.metadata.drop_all(
            bind=db.engine,
            tables=[
                AuditLog.__table__,
                CompanyModule.__table__,
                VatRate.__table__,
                UserPermission.__table__,
                RolePermission.__table__,
                UserRole.__table__,
                Permission.__table__,
                Role.__table__,
            ],
        )


def _as_client(client, user_id: int) -> None:
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _setup_company(
    company_id: int, *, admin_login: str = "admin-a"
) -> tuple[User, Role, Role, dict[str, Permission]]:
    admin_role = Role(name="Administrator", description="Admin", company_id=company_id)
    user_role = Role(name="Użytkownik", description="User", company_id=company_id)
    db.session.add_all([admin_role, user_role])
    db.session.flush()
    admin = User(
        login=admin_login,
        password_hash=generate_password_hash("password123"),
        company_id=company_id,
    )
    db.session.add(admin)
    db.session.flush()
    permissions = {}
    for definition in PERMISSION_CATALOG:
        permission = Permission(
            name=definition.code, description=definition.label, company_id=company_id
        )
        db.session.add(permission)
        db.session.flush()
        permissions[definition.code] = permission
        db.session.add(
            RolePermission(
                role_id=admin_role.id, permission_id=permission.id, company_id=company_id
            )
        )
    db.session.add(UserRole(user_id=admin.id, role_id=admin_role.id, company_id=company_id))
    db.session.commit()
    return admin, admin_role, user_role, permissions


def _ordinary_user(company_id: int, role: Role, login: str) -> User:
    user = User(
        login=login, password_hash=generate_password_hash("password123"), company_id=company_id
    )
    db.session.add(user)
    db.session.flush()
    db.session.add(UserRole(user_id=user.id, role_id=role.id, company_id=company_id))
    db.session.commit()
    return user


def test_admin_sees_only_users_of_own_company(client, app, rbac_schema):
    with app.app_context():
        company_a = app.config["TEST_COMPANY_ID"]
        admin, _, _, _ = _setup_company(company_a)
        other = Company(name="Other", prefix="RBACOTHER")
        db.session.add(other)
        db.session.flush()
        _setup_company(other.id, admin_login="admin-b")
        own_user = User(login="own-user", password_hash="x", company_id=company_a)
        foreign_user = User(login="foreign-user", password_hash="x", company_id=other.id)
        db.session.add_all([own_user, foreign_user])
        db.session.commit()
        admin_id = admin.id
    _as_client(client, admin_id)
    response = client.get("/users/?q=user")
    assert response.status_code == 200
    assert b"own-user" in response.data
    assert b"foreign-user" not in response.data


def test_admin_cannot_modify_user_from_other_company(client, app, rbac_schema):
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        other = Company(name="Foreign", prefix="FOREIGN")
        db.session.add(other)
        db.session.flush()
        target = User(login="foreign-target", password_hash="x", company_id=other.id)
        db.session.add(target)
        db.session.commit()
        admin_id, target_id = admin.id, target.id
    app.config["WTF_CSRF_ENABLED"] = False
    _as_client(client, admin_id)
    response = client.post(f"/users/{target_id}/edit", data={"login": "hacked"})
    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint", ["/dashboard/", "/customers/", "/catalog/parts", "/orders/999/readiness"]
)
def test_user_without_permission_gets_403(client, app, rbac_schema, endpoint):
    with app.app_context():
        _, _, user_role, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        user = _ordinary_user(app.config["TEST_COMPANY_ID"], user_role, "no-permission")
        user_id = user.id
    _as_client(client, user_id)
    assert client.get(endpoint).status_code == 403


def test_direct_permission_allows_dashboard(client, app, rbac_schema):
    with app.app_context():
        _, _, user_role, permissions = _setup_company(app.config["TEST_COMPANY_ID"])
        user = _ordinary_user(app.config["TEST_COMPANY_ID"], user_role, "reader")
        db.session.add(
            UserPermission(
                user_id=user.id,
                permission_id=permissions["dashboard.read"].id,
                company_id=user.company_id,
            )
        )
        db.session.commit()
        user_id = user.id
    _as_client(client, user_id)
    assert client.get("/dashboard/").status_code == 200
    assert client.get("/customers/").status_code == 403


def test_ajax_endpoint_is_protected_by_rbac(client, app, rbac_schema):
    with app.app_context():
        _, _, user_role, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        user = _ordinary_user(app.config["TEST_COMPANY_ID"], user_role, "ajax-user")
        user_id = user.id
    _as_client(client, user_id)
    response = client.get(
        "/orders/123/items/search", headers={"X-Requested-With": "XMLHttpRequest"}
    )
    assert response.status_code == 403


def test_admin_cannot_assign_platform_role_or_foreign_permission(client, app, rbac_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, user_role, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        user = _ordinary_user(app.config["TEST_COMPANY_ID"], user_role, "target")
        foreign = Company(name="Foreign grant", prefix="FOREIGNGR")
        db.session.add(foreign)
        db.session.flush()
        global_role = Role(name="Super Admin", company_id=None)
        db.session.add(global_role)
        foreign_permission = Permission(name="customers.read", company_id=foreign.id)
        db.session.add(foreign_permission)
        db.session.commit()
        admin_id, user_id, global_role_id = admin.id, user.id, global_role.id
    _as_client(client, admin_id)
    response = client.post(
        f"/users/{user_id}/edit",
        data={
            "login": "target",
            "role_id": str(global_role_id),
            "permission_codes": ["customers.read"],
        },
    )
    assert response.status_code == 200
    with app.app_context():
        saved = db.session.get(User, user_id)
        assert all(
            link.role.company_id == app.config["TEST_COMPANY_ID"] for link in saved.user_roles
        )


def test_admin_cannot_raise_own_permissions(client, app, rbac_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, user_role, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        admin_id, user_role_id = admin.id, user_role.id
    _as_client(client, admin_id)
    response = client.post(
        f"/users/{admin_id}/edit",
        data={
            "login": admin.login,
            "role_id": str(user_role_id),
            "permission_codes": [],
        },
    )
    assert response.status_code == 200
    with app.app_context():
        assert has_company_admin_role(db.session.get(User, admin_id), app.config["TEST_COMPANY_ID"])


def test_cannot_deactivate_last_company_admin(client, app, rbac_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        actor = admin.id
    _as_client(client, actor)
    response = client.post(f"/users/{actor}/toggle")
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(User, actor).is_active is True


def test_admin_can_create_user_and_audit_permissions(client, app, rbac_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, user_role, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        admin_id, role_id = admin.id, user_role.id
    _as_client(client, admin_id)
    response = client.post(
        "/users/new",
        data={
            "login": "created-user",
            "email": "created@example.com",
            "password": "new-password",
            "role_id": str(role_id),
            "permission_codes": ["customers.read", "orders.read"],
        },
    )
    assert response.status_code == 302
    with app.app_context():
        created = db.session.scalar(db.select(User).where(User.login == "created-user"))
        assert created.company_id == app.config["TEST_COMPANY_ID"]
        assert {grant.permission.name for grant in created.user_permissions} == {
            "customers.read",
            "orders.read",
        }
        assert (
            db.session.query(AuditLog)
            .filter_by(action="USER_CREATED", object_id=str(created.id))
            .count()
            == 1
        )


def test_deactivated_user_is_denied_even_with_grant(client, app, rbac_schema):
    with app.app_context():
        _, _, user_role, permissions = _setup_company(app.config["TEST_COMPANY_ID"])
        user = _ordinary_user(app.config["TEST_COMPANY_ID"], user_role, "disabled-grant")
        db.session.add(
            UserPermission(
                user_id=user.id,
                permission_id=permissions["dashboard.read"].id,
                company_id=user.company_id,
            )
        )
        user.is_active = False
        db.session.commit()
        user_id = user.id
    _as_client(client, user_id)
    assert client.get("/dashboard/").status_code == 302


def test_super_admin_platform_panel_remains_available(client, app, rbac_schema):
    from app.platform_admin.cli import create_super_admin

    with app.app_context():
        super_admin = create_super_admin(
            login="rbac-super",
            password="very-long-password",
            email=None,
            first_name=None,
            last_name=None,
        )
        super_id = super_admin.id
    _as_client(client, super_id)
    assert client.get("/platform-admin/").status_code == 200


def _enable_orders_only(company_id: int) -> None:
    db.session.add(CompanyModule(company_id=company_id, module_code="ORDERS", is_enabled=True))
    db.session.commit()


@pytest.mark.parametrize("endpoint", ["/orders/", "/customers/", "/devices/"])
def test_admin_is_blocked_without_orders_module(client, app, rbac_schema, endpoint):
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        admin_id = admin.id
    _as_client(client, admin_id)
    assert client.get(endpoint).status_code == 403


@pytest.mark.parametrize(
    "endpoint", ["/inventory/", "/part-demands/", "/purchase-orders/", "/goods-receipts/"]
)
def test_admin_is_blocked_without_inventory_module(client, app, rbac_schema, endpoint):
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        admin_id = admin.id
    _as_client(client, admin_id)
    assert client.get(endpoint).status_code == 403


def test_order_item_part_reservation_requires_inventory(client, app, rbac_schema, monkeypatch):
    from app.orders import routes

    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        _enable_orders_only(admin.company_id)
        admin_id = admin.id
    _as_client(client, admin_id)
    form = SimpleNamespace(
        validate_on_submit=lambda: True,
        item_type=SimpleNamespace(data="PART"),
    )
    monkeypatch.setattr(routes, "_order_item_form", lambda company_id: form)
    assert client.post("/orders/123/items").status_code == 403


def test_readiness_and_return_reservation_require_inventory(client, app, rbac_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        _enable_orders_only(admin.company_id)
        admin_id = admin.id
    _as_client(client, admin_id)
    assert client.post("/orders/123/readiness/reserve").status_code == 403
    assert client.post("/orders/123/items/1/return").status_code == 403


def test_service_order_item_does_not_require_inventory(client, app, rbac_schema, monkeypatch):
    from app.orders import routes

    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        _enable_orders_only(admin.company_id)
        admin_id = admin.id
    _as_client(client, admin_id)
    form = SimpleNamespace(
        validate_on_submit=lambda: True,
        item_type=SimpleNamespace(data="SERVICE"),
        item_id=SimpleNamespace(data="1"),
        quantity=SimpleNamespace(data="1"),
        unit_price_net=SimpleNamespace(data="10"),
        discount_percent=SimpleNamespace(data="0"),
        notes=SimpleNamespace(data=""),
        allocation_mode=SimpleNamespace(data="direct"),
    )
    monkeypatch.setattr(routes, "_order_item_form", lambda company_id: form)
    monkeypatch.setattr(
        routes.order_item_service, "add_item", lambda **kwargs: SimpleNamespace(id=1)
    )
    monkeypatch.setattr(routes.order_item_service, "list_items", lambda **kwargs: [])
    monkeypatch.setattr(
        routes.order_item_service, "compute_totals", lambda items: SimpleNamespace()
    )
    monkeypatch.setattr(routes, "render_template", lambda *args, **kwargs: "")
    assert client.post("/orders/123/items").status_code == 200


def test_vat_settings_do_not_require_inventory(client, app, rbac_schema):
    with app.app_context():
        admin, _, _, _ = _setup_company(app.config["TEST_COMPANY_ID"])
        admin_id = admin.id
    _as_client(client, admin_id)
    assert client.get("/catalog/vat-rates").status_code == 200


def has_company_admin_role(actor, company_id):
    return any(
        link.role.company_id == company_id and link.role.name.lower() == "administrator"
        for link in actor.user_roles
    )
