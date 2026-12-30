from __future__ import annotations

from datetime import date

import pytest
from click.testing import CliRunner

from app import create_app
from app.core.security import SUPER_ADMIN_ROLE_NAME, is_super_admin
from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole
from app.platform_admin.cli import create_super_admin


@pytest.fixture()
def platform_schema(app):
    with app.app_context():
        db.Model.metadata.create_all(
            bind=db.engine,
            tables=[Role.__table__, UserRole.__table__, AuditLog.__table__],
        )
    yield
    with app.app_context():
        db.session.remove()
        db.Model.metadata.drop_all(
            bind=db.engine,
            tables=[AuditLog.__table__, UserRole.__table__, Role.__table__],
        )


def _as_client_user(client, user_id: int) -> None:
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _super_admin() -> User:
    user = create_super_admin(
        login="platform-admin",
        password="very-long-secret-password",
        email="platform@example.test",
        first_name="Platform",
        last_name="Admin",
    )
    assert user is not None
    return user


def _company_admin(company_id: int) -> User:
    role = Role(name="Administrator", description="Company admin", company_id=company_id)
    user = User(login="company-admin", password_hash="hash", company_id=company_id)
    db.session.add_all([role, user])
    db.session.flush()
    db.session.add(UserRole(user_id=user.id, role_id=role.id, company_id=company_id))
    db.session.commit()
    return user


def _csrf(client) -> str:
    with client.session_transaction() as session:
        session["csrf_token"] = "platform-test-token"
    return "platform-test-token"


def test_super_admin_can_open_platform_panel(client, app, platform_schema):
    with app.app_context():
        user = _super_admin()
        user_id = user.id
    _as_client_user(client, user_id)
    response = client.get("/platform-admin/")
    assert response.status_code == 200
    assert b"Administracja platformy" in response.data


@pytest.mark.parametrize("actor_kind", ["ordinary", "company_admin"])
def test_non_super_admin_cannot_open_platform_panel(client, app, platform_schema, actor_kind):
    with app.app_context():
        if actor_kind == "company_admin":
            user = _company_admin(app.config["TEST_COMPANY_ID"])
        else:
            user = db.session.get(User, app.config["TEST_USER_ID"])
        user_id = user.id
    _as_client_user(client, user_id)
    assert client.get("/platform-admin/").status_code == 403
    assert client.get("/platform-admin/companies").status_code == 403


def test_company_admin_cannot_create_super_admin_via_http(client, app, platform_schema):
    with app.app_context():
        user = _company_admin(app.config["TEST_COMPANY_ID"])
        user_id = user.id
    _as_client_user(client, user_id)
    response = client.post(
        "/platform-admin/companies/new",
        data={
            "name": "Evil platform",
            "prefix": "EVIL",
            "is_active": "1",
            "role": SUPER_ADMIN_ROLE_NAME,
        },
    )
    assert response.status_code in {400, 403}
    with app.app_context():
        assert db.session.query(Role).filter(Role.name == SUPER_ADMIN_ROLE_NAME).count() == 0
        assert db.session.query(User).filter(User.company_id.is_(None)).count() == 0


def test_super_admin_can_create_edit_and_toggle_company(client, app, platform_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        user = _super_admin()
        user_id = user.id
    _as_client_user(client, user_id)

    created = client.post(
        "/platform-admin/companies/new",
        data={
            "name": "Nowa Firma",
            "short_name": "NF",
            "prefix": "NF",
            "nip": "1234567890",
            "address": "Testowa 1",
            "postal_code": "00-001",
            "city": "Warszawa",
            "email": "firma@example.com",
            "phone": "123",
            "is_active": "1",
        },
    )
    assert created.status_code == 302, created.get_data(as_text=True)
    with app.app_context():
        company = db.session.scalar(db.select(Company).where(Company.name == "Nowa Firma"))
        company_id = company.id
    edit = client.post(
        f"/platform-admin/companies/{company_id}/edit",
        data={
            "name": "Zmieniona Firma",
            "prefix": "NF2",
            "nip": "9876543210",
            "address": "Nowa 2",
            "postal_code": "00-002",
            "city": "Kraków",
            "email": "new@example.com",
            "phone": "456",
            "is_active": "1",
        },
    )
    assert edit.status_code == 302
    deactivated = client.post(f"/platform-admin/companies/{company_id}/toggle")
    assert deactivated.status_code == 302
    with app.app_context():
        assert db.session.get(Company, company_id).is_active is False
    activated = client.post(f"/platform-admin/companies/{company_id}/toggle")
    assert activated.status_code == 302
    with app.app_context():
        assert db.session.get(Company, company_id).is_active is True
        assert (
            db.session.query(AuditLog).filter(AuditLog.action.like("PLATFORM_COMPANY_%")).count()
            == 4
        )


def test_company_admin_cannot_modify_another_company(client, app, platform_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        other = Company(name="Other", prefix="OTHER")
        db.session.add(other)
        db.session.flush()
        actor = _company_admin(app.config["TEST_COMPANY_ID"])
        actor_id, other_id = actor.id, other.id
        db.session.commit()
    _as_client_user(client, actor_id)
    response = client.post(
        f"/platform-admin/companies/{other_id}/edit", data={"name": "Hacked", "prefix": "HACK"}
    )
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(Company, other_id).name == "Other"


def test_manipulated_company_id_does_not_cross_tenant_boundary(client, app, platform_schema):
    with app.app_context():
        actor = _company_admin(app.config["TEST_COMPANY_ID"])
        other = Company(name="Foreign", prefix="FOREIGN")
        db.session.add(other)
        db.session.commit()
        actor_id, other_id = actor.id, other.id
    _as_client_user(client, actor_id)
    response = client.get(
        f"/platform-admin/companies/{other_id}?company_id={app.config['TEST_COMPANY_ID']}"
    )
    assert response.status_code == 403


def test_deactivated_company_blocks_new_and_existing_session(client, app, platform_schema):
    with app.app_context():
        company = db.session.get(Company, app.config["TEST_COMPANY_ID"])
        user = db.session.get(User, app.config["TEST_USER_ID"])
        user.password_hash = __import__("werkzeug.security").security.generate_password_hash(
            "secret"
        )
        db.session.commit()
        user_id = user.id
        login = user.login
    _as_client_user(client, user_id)
    assert client.get("/dashboard/").status_code == 200
    with app.app_context():
        company = db.session.get(Company, app.config["TEST_COMPANY_ID"])
        company.is_active = False
        db.session.commit()
    assert client.get("/dashboard/").status_code == 302
    assert client.post("/login", data={"login": login, "password": "secret"}).status_code in {
        200,
        400,
    }


def test_only_one_super_admin_is_created(app, platform_schema):
    with app.app_context():
        first = _super_admin()
        second = create_super_admin(
            login="platform-second",
            password="very-long-secret-password",
            email=None,
            first_name=None,
            last_name=None,
        )
        assert first is not None and second is None
        assert db.session.query(User).filter(User.company_id.is_(None)).count() == 1
        assert (
            db.session.query(Role)
            .filter(Role.company_id.is_(None), Role.name == SUPER_ADMIN_ROLE_NAME)
            .count()
            == 1
        )
        assert is_super_admin(first)


def test_cli_creates_super_admin_without_persisting_password(app, platform_schema):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=[
            "create-super-admin",
            "--login",
            "cli-platform",
            "--email",
            "cli@example.test",
            "--first-name",
            "CLI",
            "--last-name",
            "Admin",
        ],
        input="very-long-secret-password\nvery-long-secret-password\n",
    )
    assert result.exit_code == 0, result.output
    assert "very-long-secret-password" not in result.output
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.login == "cli-platform"))
        assert user is not None and user.company_id is None
        assert user.password_hash != "very-long-secret-password"
        audit = db.session.query(AuditLog).filter_by(action="PLATFORM_SUPER_ADMIN_CREATED").one()
        assert "password" not in (audit.description or "").lower()


def test_super_admin_login_redirects_to_platform(client, app, platform_schema):
    with app.app_context():
        _super_admin()
    response = client.post(
        "/login", data={"login": "platform-admin", "password": "very-long-secret-password"}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/platform-admin/")
