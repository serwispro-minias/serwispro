from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.security import require_super_admin
from app.modules import MODULE_CODES, MODULE_LABELS, company_module_service
from app.modules.service import ModuleActivationError

from . import bp
from .forms import CompanyForm
from .service import platform_company_service


def _require_access() -> None:
    require_super_admin(current_user)


@bp.route("/")
@login_required
def dashboard():
    _require_access()
    return render_template("platform_admin/dashboard.html", **platform_company_service.dashboard())


@bp.route("/companies")
@login_required
def companies():
    _require_access()
    query = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "all").strip().lower()
    if status not in {"all", "active", "inactive"}:
        status = "all"
    return render_template(
        "platform_admin/companies.html",
        rows=platform_company_service.list_companies(query=query, status=status),
        query=query,
        status=status,
    )


@bp.route("/companies/new", methods=["GET", "POST"])
@login_required
def company_create():
    _require_access()
    form = CompanyForm()
    if form.validate_on_submit():
        try:
            company = platform_company_service.save_company(company=None, data=dict(form.data))
        except ValueError as exc:
            flash(str(exc), "danger")
        else:
            flash("Firma została utworzona.", "success")
            return redirect(url_for("platform_admin.company_details", company_id=company.id))
    return render_template("platform_admin/company_form.html", form=form, company=None)


@bp.route("/companies/<int:company_id>")
@login_required
def company_details(company_id: int):
    _require_access()
    company = platform_company_service.get_company(company_id)
    if company is None:
        abort(404)
    return render_template(
        "platform_admin/company_details.html",
        company=company,
        users=platform_company_service.list_company_users(company_id),
        module_codes=MODULE_CODES,
        module_labels=MODULE_LABELS,
        module_states=company_module_service.module_states(company_id),
    )


@bp.route("/companies/<int:company_id>/edit", methods=["GET", "POST"])
@login_required
def company_edit(company_id: int):
    _require_access()
    company = platform_company_service.get_company(company_id)
    if company is None:
        abort(404)
    form = CompanyForm(obj=company)
    if form.validate_on_submit():
        try:
            platform_company_service.save_company(company=company, data=dict(form.data))
        except ValueError as exc:
            flash(str(exc), "danger")
        else:
            flash("Dane firmy zostały zapisane.", "success")
            return redirect(url_for("platform_admin.company_details", company_id=company.id))
    return render_template("platform_admin/company_form.html", form=form, company=company)


@bp.route("/companies/<int:company_id>/toggle", methods=["POST"])
@login_required
def company_toggle(company_id: int):
    _require_access()
    company = platform_company_service.get_company(company_id)
    if company is None:
        abort(404)
    active = platform_company_service.toggle_company(company)
    flash("Firma została aktywowana." if active else "Firma została dezaktywowana.", "success")
    return redirect(url_for("platform_admin.company_details", company_id=company.id))


@bp.route("/companies/<int:company_id>/modules/<module_code>", methods=["POST"])
@login_required
def company_module_toggle(company_id: int, module_code: str):
    _require_access()
    company = platform_company_service.get_company(company_id)
    if company is None:
        abort(404)
    action = (request.form.get("action") or "").strip().lower()
    if action not in {"enable", "disable"}:
        abort(400)
    enabled = action == "enable"
    disable_estimates = bool(request.form.get("disable_estimates"))
    try:
        company_module_service.set_enabled(
            company_id=company.id,
            module_code=module_code,
            enabled=enabled,
            actor=current_user,
            disable_estimates=disable_estimates,
            ip_address=request.remote_addr,
        )
    except ModuleActivationError as exc:
        flash(str(exc), "danger")
    else:
        flash("Status modułu został zapisany.", "success")
    return redirect(url_for("platform_admin.company_details", company_id=company.id))
