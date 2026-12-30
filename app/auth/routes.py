# -*- coding: utf-8 -*-

from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_user, logout_user
from sqlalchemy import select
from werkzeug.security import check_password_hash

from app.core.security import is_super_admin, record_audit_event
from app.extensions import db
from app.models.user import User

bp = Blueprint("auth", __name__)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _is_account_allowed(user: User) -> bool:
    company = user.company
    platform_admin = is_super_admin(user)
    return bool(
        user.is_active
        and user.deleted_at is None
        and (
            platform_admin
            or (company is not None and company.is_active and company.deleted_at is None)
        )
        and (user.locked_until is None or user.locked_until <= _now())
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_value = (request.form.get("login") or "").strip()
        password = request.form.get("password")
        user = db.session.scalar(select(User).where(User.login == login_value).limit(1))
        password_valid = bool(
            user
            and password
            and _is_account_allowed(user)
            and check_password_hash(user.password_hash, password)
        )

        if password_valid and user is not None:
            user.failed_login_attempts = 0
            user.locked_until = None
            user.last_login_at = _now()
            user.updated_by = user.id
            record_audit_event(
                action="AUTH_LOGIN_SUCCESS",
                actor=user,
                company_id=user.company_id,
                object_type="User",
                object_id=user.id,
                description="Prawidłowe logowanie.",
                ip_address=request.remote_addr,
            )
            db.session.commit()
            login_user(user)
            current_app.logger.info("auth.login: successful authentication for user_id=%s", user.id)
            return redirect(
                url_for("platform_admin.dashboard")
                if is_super_admin(user)
                else url_for("dashboard.index")
            )

        if (
            user is not None
            and (is_super_admin(user) or (user.company is not None and user.company.is_active))
            and not user.deleted_at
            and user.is_active
        ):
            if user.locked_until is None or user.locked_until <= _now():
                user.failed_login_attempts = int(user.failed_login_attempts or 0) + 1
                maximum = max(1, int(current_app.config["LOGIN_MAX_FAILED_ATTEMPTS"]))
                if user.failed_login_attempts >= maximum:
                    user.locked_until = _now() + timedelta(
                        minutes=int(current_app.config["LOGIN_LOCK_MINUTES"])
                    )
            user.updated_by = user.id

        record_audit_event(
            action="AUTH_LOGIN_FAILED",
            actor=user,
            company_id=getattr(user, "company_id", None),
            object_type="User" if user is not None else None,
            object_id=getattr(user, "id", None),
            description="Nieudana próba logowania.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        current_app.logger.warning(
            "auth.login: authentication failed from ip=%s", request.remote_addr
        )
        flash("Nieprawidłowy login lub hasło")

    return render_template("login.html")


@bp.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
