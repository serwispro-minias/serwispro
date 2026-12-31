from __future__ import annotations

from datetime import datetime, timezone
from typing import cast

from flask import Flask, jsonify, render_template, request
from flask_login import login_required
from flask_wtf.csrf import CSRFError, generate_csrf
from sqlalchemy import and_, or_, select
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.api import bp as api_bp
from app.auth import bp as auth_bp
from app.catalog import bp as catalog_bp
from app.common import bp as common_bp
from app.customers import bp as customers_bp
from app.dashboard import bp as dashboard_bp
from app.devices import bp as devices_bp
from app.estimate_approval import bp as estimate_approval_bp
from app.extensions import csrf, db, login_manager, migrate
from app.goods_receipts import bp as goods_receipts_bp
from app.inventory import bp as inventory_bp
from app.models import Company, User
from app.opening_balances import bp as opening_balances_bp
from app.order_photos import bp as order_photos_bp
from app.orders import bp as orders_bp
from app.part_demands import bp as part_demands_bp
from app.platform_admin import bp as platform_admin_bp
from app.purchase_orders import bp as purchase_orders_bp
from app.reports import bp as reports_bp
from app.services import bp as services_bp
from app.settings import bp as settings_bp
from app.stock_issues import bp as stock_issues_bp
from app.technician_tasks import bp as technician_tasks_bp
from app.users import bp as users_bp
from app.utils import bp as utils_bp
from app.workflow import bp as workflow_bp
from config import get_config


def create_app(environment: str | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config["JSON_AS_ASCII"] = False

    app.config.from_object(get_config(environment))
    app.config.from_pyfile("config.py", silent=True)
    if not app.config["TESTING"] and not app.config["DEBUG"] and not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY must be configured in production.")
    if app.config.get("TRUST_PROXY_HEADERS"):
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=int(app.config.get("PROXY_FIX_X_FOR", 1)),
            x_proto=int(app.config.get("PROXY_FIX_X_PROTO", 1)),
            x_host=int(app.config.get("PROXY_FIX_X_HOST", 0)),
        )

    register_extensions(app)
    register_error_handlers(app)
    app.jinja_env.globals["csrf_token"] = generate_csrf
    from flask_login import current_user

    from app.settings.access import has_company_admin_role

    app.jinja_env.globals["has_company_admin_role"] = lambda: has_company_admin_role(
        current_user, getattr(current_user, "company_id", None)
    )
    from app.core.security import is_super_admin
    from app.rbac import has_permission, register_rbac_guard

    app.jinja_env.globals["is_super_admin"] = is_super_admin
    app.jinja_env.globals["has_permission"] = lambda code: has_permission(
        current_user, code, getattr(current_user, "company_id", None)
    )
    register_rbac_guard(app)
    from app.modules import company_module_service

    app.config.setdefault(
        "RBAC_MODULE_ACCESS_CHECKER",
        lambda company_id, module_code: company_module_service.is_enabled(company_id, module_code),
    )
    register_blueprints(app)
    register_routes(app)
    from app.order_photos.cli import register_cli as register_order_photo_cli
    from app.platform_admin.cli import register_super_admin_cli

    register_order_photo_cli(app)
    register_super_admin_cli(app)

    return app


def register_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        user = db.session.scalar(
            select(User)
            .outerjoin(Company, Company.id == User.company_id)
            .where(User.id == int(user_id))
            .where(User.is_active.is_(True), User.deleted_at.is_(None))
            .where(
                or_(
                    and_(
                        User.company_id.is_not(None),
                        Company.is_active.is_(True),
                        Company.deleted_at.is_(None),
                    ),
                    User.company_id.is_(None),
                )
            )
            .where(or_(User.locked_until.is_(None), User.locked_until <= now))
        )
        if user is None:
            return None
        if user.company_id is None:
            from app.core.security import is_super_admin

            return user if is_super_admin(user) else None
        return user


def register_blueprints(app: Flask) -> None:
    for blueprint in [
        auth_bp,
        dashboard_bp,
        customers_bp,
        devices_bp,
        estimate_approval_bp,
        orders_bp,
        order_photos_bp,
        part_demands_bp,
        purchase_orders_bp,
        platform_admin_bp,
        catalog_bp,
        inventory_bp,
        goods_receipts_bp,
        opening_balances_bp,
        stock_issues_bp,
        reports_bp,
        settings_bp,
        technician_tasks_bp,
        users_bp,
        common_bp,
        services_bp,
        workflow_bp,
        api_bp,
        utils_bp,
    ]:
        app.register_blueprint(blueprint)


def register_routes(app: Flask) -> None:
    @app.route("/")
    def index() -> str:
        return (
            "<h1>SerwisPRO</h1>"
            "<p>System działa poprawnie.</p>"
            '<p><a href="/login">Logowanie</a></p>'
        )

    @app.route("/dashboard")
    @login_required
    def dashboard() -> str:
        return render_template("dashboard/index.html")


def _wants_json() -> bool:
    ajax_endpoints = {
        "orders.readiness",
        "orders.reserve_available_for_readiness",
        "orders.add_timeline_entry",
        "orders.add_order_item",
        "orders.use_order_item",
        "orders.return_order_item",
        "orders.add_order_part_usage",
        "part_demands.search_orders",
        "part_demands.search_parts",
        "part_demands.search_order_items",
        "part_demands.selection_metrics",
    }
    return (
        request.is_json
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.path.startswith("/api/")
        or request.endpoint in ajax_endpoints
    )


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error: CSRFError):
        app.logger.warning("CSRF validation failed for %s", request.path)
        if _wants_json():
            return jsonify({"ok": False, "message": "Nieprawidłowy lub brakujący token CSRF."}), 400
        return (
            render_template(
                "errors.html",
                title="Nieprawidłowe żądanie",
                message="Nie udało się zweryfikować żądania.",
            ),
            400,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        if isinstance(error, HTTPException):
            return _handle_http_error(error)
        app.logger.exception("Unhandled application exception on %s", request.path)
        db.session.rollback()
        if _wants_json():
            return jsonify({"ok": False, "message": "Wystąpił nieoczekiwany błąd."}), 500
        return (
            render_template(
                "errors.html", title="Błąd serwera", message="Wystąpił nieoczekiwany błąd."
            ),
            500,
        )

    def _handle_http_error(error: HTTPException):
        code = error.code or 500
        messages = {
            400: "Żądanie jest nieprawidłowe.",
            403: "Brak dostępu do zasobu.",
            404: "Nie znaleziono zasobu.",
        }
        message = messages.get(code, "Nie udało się wykonać operacji.")
        if _wants_json():
            return jsonify({"ok": False, "message": message}), code
        return render_template("errors.html", title=f"Błąd {code}", message=message), code
