from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.security import current_company_id
from app.rbac.permissions import grouped_permissions
from app.settings.access import has_company_admin_role

from . import bp
from .forms import CompanyUserForm
from .service import CompanyUserError, company_user_service


def _context() -> int:
    company_id = current_company_id(current_user)
    if not has_company_admin_role(current_user, company_id):
        abort(403)
    return company_id


def _prepare_form(form: CompanyUserForm, company_id: int, user=None) -> None:
    roles = company_user_service.list_roles(company_id=company_id)
    form.role_id.choices = [(role.id, role.name) for role in roles]
    permissions = company_user_service.list_permissions(company_id=company_id)
    form.permission_codes.choices = [
        (permission.name, permission.name) for permission in permissions
    ]
    if request.method == "GET" and user is not None:
        role_ids = company_user_service.user_role_ids(user, company_id=company_id)
        form.login.data = user.login
        form.email.data = user.email
        form.first_name.data = user.first_name
        form.last_name.data = user.last_name
        form.phone.data = user.phone
        form.role_id.data = role_ids[0] if role_ids else None
        form.permission_codes.data = sorted(
            company_user_service.user_permission_codes(user, company_id=company_id)
        )


@bp.route("/")
@login_required
def index():
    company_id = _context()
    query = (request.args.get("q") or "").strip()
    return render_template(
        "users/index.html",
        users=company_user_service.list_users(company_id=company_id, query=query),
        query=query,
    )


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    company_id = _context()
    form = CompanyUserForm()
    _prepare_form(form, company_id)
    if form.validate_on_submit():
        try:
            user = company_user_service.create_user(
                actor=current_user, company_id=company_id, data=dict(form.data)
            )
        except CompanyUserError as exc:
            flash(str(exc), "danger")
        else:
            flash("Użytkownik został utworzony.", "success")
            return redirect(url_for("users.edit", user_id=user))
    return render_template(
        "users/form.html", form=form, user=None, permission_groups=grouped_permissions()
    )


@bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit(user_id: int):
    company_id = _context()
    user = company_user_service.get_user(user_id=user_id, company_id=company_id)
    if user is None:
        abort(404)
    form = CompanyUserForm()
    _prepare_form(form, company_id, user)
    if form.validate_on_submit():
        try:
            company_user_service.update_user(
                actor=current_user, user=user, company_id=company_id, data=dict(form.data)
            )
        except CompanyUserError as exc:
            flash(str(exc), "danger")
        else:
            flash("Dane użytkownika zostały zapisane.", "success")
            return redirect(url_for("users.edit", user_id=user.id))
    return render_template(
        "users/form.html", form=form, user=user, permission_groups=grouped_permissions()
    )


@bp.route("/<int:user_id>/toggle", methods=["POST"])
@login_required
def toggle(user_id: int):
    company_id = _context()
    user = company_user_service.get_user(user_id=user_id, company_id=company_id)
    if user is None:
        abort(404)
    try:
        active = company_user_service.toggle_user(
            actor=current_user, user=user, company_id=company_id
        )
    except CompanyUserError as exc:
        flash(str(exc), "danger")
    else:
        flash("Konto zostało aktywowane." if active else "Konto zostało dezaktywowane.", "success")
    return redirect(url_for("users.index"))
