from __future__ import annotations

from datetime import date

import pytest
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models.company import Company
from app.models.company_module import CompanyModule
from app.models.customer import Customer
from app.models.device import Device
from app.models.estimate_approval_token import EstimateApprovalToken
from app.models.role import Role
from app.models.service_estimate import ServiceEstimate
from app.models.service_estimate_item import ServiceEstimateItem
from app.models.service_order import ServiceOrder
from app.models.setting import Setting
from app.models.user import User
from app.models.user_role import UserRole
from app.modules import company_module_service
from app.platform_admin.cli import create_super_admin


@pytest.fixture()
def module_schema(app):
    app.config["RBAC_ENFORCE"] = False
    with app.app_context():
        db.Model.metadata.create_all(
            bind=db.engine,
            tables=[
                Role.__table__,
                UserRole.__table__,
                CompanyModule.__table__,
                Setting.__table__,
                Customer.__table__,
                Device.__table__,
                ServiceOrder.__table__,
                ServiceEstimate.__table__,
                ServiceEstimateItem.__table__,
                EstimateApprovalToken.__table__,
            ],
        )
    yield
    with app.app_context():
        db.session.remove()
        db.Model.metadata.drop_all(
            bind=db.engine,
            tables=[
                EstimateApprovalToken.__table__,
                ServiceEstimateItem.__table__,
                ServiceEstimate.__table__,
                ServiceOrder.__table__,
                Device.__table__,
                Customer.__table__,
                CompanyModule.__table__,
                Setting.__table__,
                UserRole.__table__,
                Role.__table__,
            ],
        )


def _as(client, user_id: int):
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _super_admin():
    user = create_super_admin(
        login="module-super",
        password="very-long-password",
        email=None,
        first_name=None,
        last_name=None,
    )
    assert user is not None
    return user


def _company_admin(company_id: int) -> User:
    role = Role(name="Administrator", company_id=company_id)
    user = User(
        login=f"admin-{company_id}",
        password_hash=generate_password_hash("password"),
        company_id=company_id,
    )
    db.session.add_all([role, user])
    db.session.flush()
    db.session.add(UserRole(user_id=user.id, role_id=role.id, company_id=company_id))
    db.session.commit()
    return user


def _estimate(company_id: int):
    customer = Customer(full_name="Module Client", company_id=company_id)
    db.session.add(customer)
    db.session.flush()
    device = Device(manufacturer="A", model="B", company_id=company_id, customer_id=customer.id)
    db.session.add(device)
    db.session.flush()
    order = ServiceOrder(
        customer_id=customer.id,
        device_id=device.id,
        order_number=f"MOD-{company_id}",
        issue_description="x",
        company_id=company_id,
        intake_date=date.today(),
    )
    db.session.add(order)
    db.session.flush()
    estimate = ServiceEstimate(
        service_order_id=order.id,
        version_number=1,
        status="DRAFT",
        title="Estimate",
        company_id=company_id,
    )
    db.session.add(estimate)
    db.session.flush()
    token = EstimateApprovalToken(
        estimate_id=estimate.id,
        token=f"token-{company_id}",
        status="PENDING",
        expires_at=__import__("datetime")
        .datetime.now(__import__("datetime").timezone.utc)
        .replace(tzinfo=None)
        + __import__("datetime").timedelta(days=7),
        company_id=company_id,
    )
    db.session.add(token)
    db.session.commit()
    return order, estimate, token


def test_new_company_has_no_enabled_modules(app, module_schema):
    with app.app_context():
        company = Company(name="New modules", prefix="NEWMOD")
        db.session.add(company)
        db.session.commit()
        assert all(
            not company_module_service.is_enabled(company.id, code)
            for code in ("ORDERS", "ESTIMATES", "INVENTORY")
        )
        assert db.session.query(CompanyModule).filter_by(company_id=company.id).count() == 0


def test_dependency_rules_and_cascade_disable(app, module_schema):
    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        from app.modules.service import ModuleActivationError

        with pytest.raises(ModuleActivationError):
            company_module_service.set_enabled(
                company_id=company_id, module_code="ESTIMATES", enabled=True, actor=super_admin
            )
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        company_module_service.set_enabled(
            company_id=company_id, module_code="ESTIMATES", enabled=True, actor=super_admin
        )
        with pytest.raises(ModuleActivationError):
            company_module_service.set_enabled(
                company_id=company_id, module_code="ORDERS", enabled=False, actor=super_admin
            )
        company_module_service.set_enabled(
            company_id=company_id,
            module_code="ORDERS",
            enabled=False,
            actor=super_admin,
            disable_estimates=True,
        )
        assert not company_module_service.is_enabled(company_id, "ORDERS")
        assert not company_module_service.is_enabled(company_id, "ESTIMATES")


def test_company_modules_are_independent_and_data_preserved(client, app, module_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        other = Company(name="Other modules", prefix="OTHERMOD")
        db.session.add(other)
        db.session.flush()
        order, _, _ = _estimate(company_id)
        order_id, other_id, actor_id = order.id, other.id, super_admin.id
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
    _as(client, actor_id)
    assert (
        client.post(
            f"/platform-admin/companies/{company_id}/modules/INVENTORY", data={"action": "enable"}
        ).status_code
        == 302
    )
    with app.app_context():
        assert company_module_service.is_enabled(company_id, "INVENTORY")
        assert not company_module_service.is_enabled(other_id, "INVENTORY")
    client.post(
        f"/platform-admin/companies/{company_id}/modules/INVENTORY", data={"action": "disable"}
    )
    with app.app_context():
        assert db.session.get(ServiceOrder, order_id) is not None
    client.post(
        f"/platform-admin/companies/{company_id}/modules/INVENTORY", data={"action": "enable"}
    )
    with app.app_context():
        assert company_module_service.is_enabled(company_id, "INVENTORY")


def test_admin_cannot_change_modules(client, app, module_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        admin = _company_admin(app.config["TEST_COMPANY_ID"])
        admin_id = admin.id
    _as(client, admin_id)
    assert (
        client.post(
            f"/platform-admin/companies/{app.config['TEST_COMPANY_ID']}/modules/ORDERS",
            data={"action": "enable"},
        ).status_code
        == 403
    )


def test_public_estimate_link_blocked_without_estimates(client, app, module_schema):
    with app.app_context():
        order, estimate, token = _estimate(app.config["TEST_COMPANY_ID"])
        estimate_id, token_value = estimate.id, token.token
    response = client.get(f"/estimate/approve/{token_value}")
    assert response.status_code == 404
    assert b"Link jest" not in response.data
    with app.app_context():
        assert db.session.query(ServiceEstimate).filter_by(id=estimate_id).one() is not None


def test_public_estimate_available_after_reactivation(client, app, module_schema):
    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        _, _, token = _estimate(company_id)
        token_value = token.token
        db.session.expire_all()
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        company_module_service.set_enabled(
            company_id=company_id, module_code="ESTIMATES", enabled=True, actor=super_admin
        )
        assert company_module_service.is_enabled(company_id, "ESTIMATES")
        from app.estimate_approval.repository import EstimateApprovalRepository

        assert EstimateApprovalRepository().get_token(token_value=token_value) is not None
        from app.estimate_approval.service import estimate_approval_service

        context = estimate_approval_service.get_public_view_context(token_value=token_value)
        assert context.token.token == token_value
    assert client.get(f"/estimate/approve/{token_value}").status_code == 200


def test_audit_records_module_changes(app, module_schema):
    from app.models.audit_log import AuditLog

    with app.app_context():
        db.Model.metadata.create_all(bind=db.engine, tables=[AuditLog.__table__])
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        row = db.session.query(AuditLog).filter_by(action="COMPANY_MODULE_ENABLED").one()
        assert f"Firma={company_id}" in row.description and "ORDERS" in row.description


def test_invalid_module_action_returns_400_without_change(client, app, module_schema):
    app.config["WTF_CSRF_ENABLED"] = False
    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        actor_id = super_admin.id
    _as(client, actor_id)
    response = client.post(
        f"/platform-admin/companies/{company_id}/modules/ORDERS", data={"action": "toggle"}
    )
    assert response.status_code == 400
    with app.app_context():
        assert db.session.query(CompanyModule).filter_by(company_id=company_id).count() == 0


def test_company_module_change_audit_has_company_fk(app, module_schema):
    from app.models.audit_log import AuditLog

    with app.app_context():
        db.Model.metadata.create_all(bind=db.engine, tables=[AuditLog.__table__])
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        row = db.session.query(AuditLog).filter_by(action="COMPANY_MODULE_ENABLED").one()
        assert row.company_id == company_id
        assert row.user_id == super_admin.id


def test_first_module_change_locks_company_before_module_rows(app, module_schema, monkeypatch):
    from app.models.company import Company

    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        original_scalar = db.session.scalar
        original_states = company_module_service.module_states
        locked_company = False

        def checked_scalar(statement):
            nonlocal locked_company
            if (
                "companies" in str(statement).lower()
                and getattr(statement, "_for_update_arg", None) is not None
            ):
                locked_company = True
            return original_scalar(statement)

        def checked_states(scope_id, *, lock=False):
            assert scope_id == company_id
            assert locked_company, "Company row must be locked before module rows are read"
            return original_states(scope_id, lock=lock)

        monkeypatch.setattr(db.session, "scalar", checked_scalar)
        monkeypatch.setattr(company_module_service, "module_states", checked_states)
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        assert company_module_service.is_enabled(company_id, "ORDERS")


def test_public_estimate_decision_is_404_if_module_disabled_during_request(
    client, app, module_schema, monkeypatch
):
    from app.estimate_approval import service as approval_module

    with app.app_context():
        super_admin = _super_admin()
        company_id = app.config["TEST_COMPANY_ID"]
        _, estimate, token = _estimate(company_id)
        estimate_id, token_value = estimate.id, token.token
        super_admin_id = super_admin.id
        company_module_service.set_enabled(
            company_id=company_id, module_code="ORDERS", enabled=True, actor=super_admin
        )
        company_module_service.set_enabled(
            company_id=company_id, module_code="ESTIMATES", enabled=True, actor=super_admin
        )
        original = approval_module.estimate_approval_service.process_customer_decision

        def disable_then_process(**kwargs):
            super_admin_live = db.session.get(User, super_admin_id)
            company_module_service.set_enabled(
                company_id=company_id,
                module_code="ESTIMATES",
                enabled=False,
                actor=super_admin_live,
            )
            return original(**kwargs)

        monkeypatch.setattr(
            approval_module.estimate_approval_service,
            "process_customer_decision",
            disable_then_process,
        )
    response = client.post(f"/estimate/approve/{token_value}", data={"decision": "ACCEPT"})
    assert response.status_code == 404
    with app.app_context():
        saved = db.session.get(ServiceEstimate, estimate_id)
        saved_token = db.session.query(EstimateApprovalToken).filter_by(token=token_value).one()
        assert saved.status == "DRAFT"
        assert saved_token.status == "PENDING"
