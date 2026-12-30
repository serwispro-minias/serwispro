from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from werkzeug.exceptions import Forbidden
from werkzeug.security import generate_password_hash

from app import create_app
from app.core.security import current_company_id
from app.dashboard.service import DashboardService
from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.company import Company
from app.models.customer import Customer
from app.models.device import Device
from app.models.part_demand import PartDemand
from app.models.service_order import ServiceOrder
from app.models.user import User
from config import ProductionConfig, get_config


@pytest.fixture()
def business_schema(app):
    with app.app_context():
        db.Model.metadata.create_all(
            bind=db.engine,
            tables=[
                AuditLog.__table__,
                Device.__table__,
                ServiceOrder.__table__,
                PartDemand.__table__,
            ],
        )
    yield
    with app.app_context():
        db.session.remove()
        db.Model.metadata.drop_all(
            bind=db.engine,
            tables=[
                PartDemand.__table__,
                ServiceOrder.__table__,
                Device.__table__,
                AuditLog.__table__,
            ],
        )


def _create_company_user(login: str, password: str = "secret") -> tuple[Company, User]:
    company = Company(name=f"Company {login}", prefix=f"{login[:8].upper()}")
    db.session.add(company)
    db.session.flush()
    user = User(login=login, password_hash=generate_password_hash(password), company_id=company.id)
    db.session.add(user)
    db.session.commit()
    return company, user


def test_current_company_id_fails_closed(app):
    with app.test_request_context("/"):
        with pytest.raises(Forbidden):
            current_company_id(type("Actor", (), {"company_id": None})())


def test_dashboard_is_scoped_to_service_order_model_and_company(app, business_schema):
    with app.app_context():
        own_company = db.session.get(Company, app.config["TEST_COMPANY_ID"])
        other_company, _ = _create_company_user("dashboard-other")

        own_customer = Customer(full_name="Own customer", company_id=own_company.id)
        other_customer = Customer(full_name="Other customer", company_id=other_company.id)
        db.session.add_all([own_customer, other_customer])
        db.session.flush()
        own_device = Device(manufacturer="Own", model="Device", company_id=own_company.id)
        other_device = Device(manufacturer="Other", model="Device", company_id=other_company.id)
        db.session.add_all([own_device, other_device])
        db.session.flush()
        own_order = ServiceOrder(
            customer_id=own_customer.id,
            device_id=own_device.id,
            order_number="OWN-1",
            status="DIAGNOSIS",
            priority="NORMAL",
            intake_date=date.today(),
            issue_description="Own order",
            company_id=own_company.id,
        )
        other_order = ServiceOrder(
            customer_id=other_customer.id,
            device_id=other_device.id,
            order_number="OTHER-1",
            status="ISSUED",
            priority="NORMAL",
            intake_date=date.today(),
            issue_description="Other order",
            company_id=other_company.id,
        )
        db.session.add_all([own_order, other_order])
        db.session.commit()

        data = DashboardService().get_dashboard_data(company_id=own_company.id)
        assert data.repairs_module_available is True
        assert data.stats.customers_count == 1
        assert data.stats.devices_count == 1
        assert data.stats.active_repairs_count == 1
        assert data.stats.completed_repairs_count == 0
        assert [row["number"] for row in data.recent_repairs] == ["OWN-1"]
        assert [row.full_name for row in data.recent_customers] == ["Own customer"]


@pytest.mark.parametrize("state", ["inactive", "deleted", "locked", "company_inactive"])
def test_login_rejects_inactive_accounts_and_companies(client, app, state):
    with app.app_context():
        company, user = _create_company_user(f"blocked-{state}")
        if state == "inactive":
            user.is_active = False
        elif state == "deleted":
            user.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
        elif state == "locked":
            user.locked_until = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
                minutes=10
            )
        else:
            company.is_active = False
        db.session.commit()
        login_value = user.login

    response = client.post("/login", data={"login": login_value, "password": "secret"})
    assert response.status_code == 200
    assert b"Nieprawid" in response.data
    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_login_updates_last_login_resets_failures_and_is_audited(client, app, business_schema):
    with app.app_context():
        _, user = _create_company_user("login-success")
        user.failed_login_attempts = 3
        db.session.commit()
        user_id = user.id

    response = client.post("/login", data={"login": "login-success", "password": "secret"})
    assert response.status_code == 302
    with app.app_context():
        saved = db.session.get(User, user_id)
        assert saved.failed_login_attempts == 0
        assert saved.last_login_at is not None
        audit = db.session.query(AuditLog).filter_by(action="AUTH_LOGIN_SUCCESS").one()
        assert audit.user_id == user_id
        assert "secret" not in str(audit.description)


def test_failed_login_uses_generic_message_and_increments_attempts(client, app):
    with app.app_context():
        _, user = _create_company_user("login-failure")
        user_id = user.id

    existing = client.post("/login", data={"login": "login-failure", "password": "wrong"})
    missing = client.post("/login", data={"login": "missing-account", "password": "wrong"})
    assert existing.status_code == missing.status_code == 200
    assert b"Nieprawid" in existing.data and b"Nieprawid" in missing.data
    with app.app_context():
        assert db.session.get(User, user_id).failed_login_attempts == 1


def test_existing_session_is_invalidated_when_user_or_company_is_disabled(auth_client, app):
    assert auth_client.get("/dashboard/").status_code == 200
    with app.app_context():
        user = db.session.get(User, app.config["TEST_USER_ID"])
        user.is_active = False
        db.session.commit()

    response = auth_client.get("/dashboard/", follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_existing_session_is_invalidated_when_company_is_disabled(auth_client, app):
    assert auth_client.get("/dashboard/").status_code == 200
    with app.app_context():
        user = db.session.get(User, app.config["TEST_USER_ID"])
        company = db.session.get(Company, user.company_id)
        company.is_active = False
        db.session.commit()

    response = auth_client.get("/dashboard/", follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_test_db_endpoint_is_not_public(client):
    response = client.get("/test-db")
    assert response.status_code == 404
    assert b"SELECT 1" not in response.data


def test_global_csrf_rejects_plain_post(client, app):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/logout")
    assert response.status_code == 405
    response = client.post("/login", data={"login": "x", "password": "y"})
    assert response.status_code == 400
    assert "Nie udało się zweryfikować żądania" in response.get_data(as_text=True)


def test_settings_require_company_admin(auth_client):
    assert auth_client.get("/settings/vat-rates").status_code == 403
    assert auth_client.get("/settings/notifications").status_code == 403
    assert auth_client.get("/settings/order-numbering").status_code == 403


def test_notification_secrets_are_not_rendered_for_admin(auth_client, app, monkeypatch):
    from app.settings import routes

    monkeypatch.setattr(routes, "has_company_admin_role", lambda actor, company_id: True)
    monkeypatch.setattr(
        routes.notification_service, "ensure_default_templates", lambda **kwargs: None
    )
    monkeypatch.setattr(
        routes.notification_service,
        "config_view",
        lambda **kwargs: {
            "email_enabled": "1",
            "sms_enabled": "1",
            "smtp_host": "smtp.example.test",
            "smtp_port": "587",
            "smtp_login": "LOGIN-SECRET",
            "smtp_password": "PASSWORD-SECRET",
            "smtp_use_tls": "1",
            "smtp_use_ssl": "0",
            "default_sender_email": "a@example.test",
            "sms_provider_name": "generic_api",
            "sms_api_url": "https://example.test",
            "sms_api_token": "TOKEN-SECRET",
            "sms_sender": "SERWIS",
        },
    )
    monkeypatch.setattr(routes.notification_service, "list_templates", lambda **kwargs: [])
    monkeypatch.setattr(routes.notification_service, "available_variables", lambda: [])

    response = auth_client.get("/settings/notifications")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'type="password"' in body
    assert "PASSWORD-SECRET" not in body
    assert "TOKEN-SECRET" not in body
    assert "LOGIN-SECRET" not in body


def test_production_requires_explicit_secret(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", None)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "configured-secret")
    app = create_app("production")
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_development_still_gets_an_automatic_secret(monkeypatch):
    app = create_app("development")
    assert app.config["SECRET_KEY"]
    assert app.config["SESSION_COOKIE_SECURE"] is False
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
