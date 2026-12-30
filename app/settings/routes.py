from __future__ import annotations

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.catalog.forms import VatRateForm
from app.core.security import current_company_id, record_audit_event
from app.extensions import db
from app.models.company import Company
from app.models.vat_rate import VatRate
from app.notifications import NotificationError, NotificationService

from . import bp
from .access import has_company_admin_role
from .forms import NotificationConfigForm, NotificationTemplateForm, ServiceOrderNumberingForm

notification_service = NotificationService()


def _company_id() -> int:
    return current_company_id(current_user)


def _branch_id() -> int | None:
    return getattr(current_user, "branch_id", None)


def _user_id() -> int | None:
    return getattr(current_user, "id", None)


def _require_company_admin(company_id: int) -> None:
    if not has_company_admin_role(current_user, company_id):
        abort(403)


@bp.route("/order-numbering", methods=["GET", "POST"])
@login_required
def order_numbering():
    company_id = _company_id()
    _require_company_admin(company_id)
    company = db.session.get(Company, company_id)
    if company is None:
        abort(404)
    form = ServiceOrderNumberingForm()
    if request.method == "GET":
        form.prefix.data = company.service_order_prefix
        form.include_year.data = company.service_order_include_year
        form.digits.data = company.service_order_number_digits
    if form.validate_on_submit():
        company.service_order_prefix = form.prefix.data.strip()
        company.service_order_include_year = bool(form.include_year.data)
        company.service_order_number_digits = form.digits.data
        record_audit_event(
            action="SETTINGS_ORDER_NUMBERING_CHANGED",
            actor=current_user,
            company_id=company_id,
            object_type="Company",
            object_id=company.id,
            description="Zmieniono numerację zleceń.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        flash(
            "Numeracja zleceń została zapisana. Wcześniejsze numery nie uległy zmianie.", "success"
        )
        return redirect(url_for("settings.order_numbering"))
    return render_template("settings/order_numbering.html", form=form)


@bp.route("/")
@login_required
def index():
    company_id = _company_id()
    _require_company_admin(company_id)
    return redirect(url_for("settings.notifications"))


@bp.route("/vat-rates", methods=["GET", "POST"])
@login_required
def vat_rates():
    company_id = _company_id()
    _require_company_admin(company_id)
    form = VatRateForm()
    edit_id = request.args.get("edit_id", type=int)
    edited = db.session.get(VatRate, edit_id) if edit_id else None
    if edited is not None and edited.company_id != company_id:
        abort(404)
    if request.method == "GET" and edited is not None:
        form.code.data = edited.code
        form.rate.data = edited.rate
        form.is_default.data = edited.is_default
        form.is_active.data = edited.is_active
    if form.validate_on_submit():
        row = edited or VatRate(company_id=company_id, branch_id=_branch_id())
        row.code = form.code.data.strip()
        row.rate = form.rate.data
        row.is_active = bool(form.is_active.data)
        row.is_default = bool(form.is_default.data)
        if row.is_default:
            VatRate.query.filter_by(company_id=company_id).update({"is_default": False})
        db.session.add(row)
        record_audit_event(
            action="SETTINGS_VAT_CHANGED",
            actor=current_user,
            company_id=company_id,
            object_type="VatRate",
            object_id=row.id,
            description="Zmieniono stawkę VAT.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        flash("Stawka VAT została zapisana.", "success")
        return redirect(url_for("settings.vat_rates"))
    rates = (
        VatRate.query.filter_by(company_id=company_id)
        .order_by(VatRate.rate.asc(), VatRate.id.asc())
        .all()
    )
    return render_template("settings/vat_rates.html", form=form, rates=rates, edited=edited)


@bp.route("/vat-rates/<int:vat_rate_id>/toggle", methods=["POST"])
@login_required
def vat_rates_toggle(vat_rate_id: int):
    company_id = _company_id()
    _require_company_admin(company_id)
    row = db.session.get(VatRate, vat_rate_id)
    if row is None or row.company_id != company_id:
        abort(404)
    row.is_active = not row.is_active
    record_audit_event(
        action="SETTINGS_VAT_STATUS_CHANGED",
        actor=current_user,
        company_id=company_id,
        object_type="VatRate",
        object_id=row.id,
        description="Zmieniono aktywność stawki VAT.",
        ip_address=request.remote_addr,
    )
    db.session.commit()
    flash("Status stawki VAT został zmieniony.", "success")
    return redirect(url_for("settings.vat_rates"))


@bp.route("/notifications", methods=["GET", "POST"])
@login_required
def notifications():
    company_id = _company_id()
    _require_company_admin(company_id)

    notification_service.ensure_default_templates(
        company_id=company_id,
        branch_id=_branch_id(),
        user_id=_user_id(),
    )

    config_form = NotificationConfigForm(prefix="cfg")
    template_form = NotificationTemplateForm(prefix="tpl")
    selected_template_id = request.args.get("template_id", type=int)

    if request.method == "POST":
        action = request.form.get("action") or ""
        if action == "save_config" and config_form.validate_on_submit():
            data = {
                "email_enabled": "1" if config_form.email_enabled.data else "0",
                "sms_enabled": "1" if config_form.sms_enabled.data else "0",
                "smtp_host": config_form.smtp_host.data or "",
                "smtp_port": config_form.smtp_port.data or "",
                "smtp_login": config_form.smtp_login.data or "",
                "smtp_password": config_form.smtp_password.data or "",
                "smtp_use_tls": "1" if config_form.smtp_use_tls.data else "0",
                "smtp_use_ssl": "1" if config_form.smtp_use_ssl.data else "0",
                "default_sender_email": config_form.default_sender_email.data or "",
                "sms_provider_name": config_form.sms_provider_name.data or "",
                "sms_api_url": config_form.sms_api_url.data or "",
                "sms_api_token": config_form.sms_api_token.data or "",
                "sms_sender": config_form.sms_sender.data or "",
            }
            notification_service.save_config(
                company_id=company_id,
                branch_id=_branch_id(),
                user_id=_user_id(),
                data=data,
            )
            record_audit_event(
                action="SETTINGS_NOTIFICATIONS_CHANGED",
                actor=current_user,
                company_id=company_id,
                object_type="Setting",
                description="Zmieniono konfigurację powiadomień; wartości sekretów nie zapisano w audycie.",
                ip_address=request.remote_addr,
            )
            db.session.commit()
            flash("Konfiguracja powiadomień została zapisana.", "success")
            return redirect(url_for("settings.notifications"))

        if action == "save_template" and template_form.validate_on_submit():
            try:
                template = notification_service.upsert_template(
                    company_id=company_id,
                    branch_id=_branch_id(),
                    user_id=_user_id(),
                    template_id=(
                        int(template_form.template_id.data)
                        if template_form.template_id.data
                        else None
                    ),
                    name=template_form.name.data,
                    event_key=template_form.event_key.data,
                    channel=template_form.channel.data,
                    subject=template_form.subject.data,
                    body=template_form.body.data,
                    is_enabled=bool(template_form.is_enabled.data),
                )
            except NotificationError as exc:
                flash(str(exc), "danger")
            else:
                flash("Szablon powiadomienia został zapisany.", "success")
                return redirect(url_for("settings.notifications", template_id=template.id))

    config_values = notification_service.config_view(company_id=company_id, branch_id=_branch_id())
    if request.method == "GET":
        config_form.email_enabled.data = config_values["email_enabled"] == "1"
        config_form.sms_enabled.data = config_values["sms_enabled"] == "1"
        config_form.smtp_host.data = config_values["smtp_host"]
        config_form.smtp_port.data = config_values["smtp_port"]
        config_form.smtp_login.data = ""
        config_form.smtp_password.data = ""
        config_form.smtp_use_tls.data = config_values["smtp_use_tls"] == "1"
        config_form.smtp_use_ssl.data = config_values["smtp_use_ssl"] == "1"
        config_form.default_sender_email.data = config_values["default_sender_email"]
        config_form.sms_provider_name.data = config_values["sms_provider_name"]
        config_form.sms_api_url.data = config_values["sms_api_url"]
        config_form.sms_api_token.data = ""
        config_form.sms_sender.data = config_values["sms_sender"]

        if selected_template_id:
            selected_template = notification_service.get_template(
                selected_template_id, company_id=company_id
            )
            if selected_template is not None:
                template_form.template_id.data = str(selected_template.id)
                template_form.name.data = selected_template.name
                template_form.event_key.data = selected_template.event_key
                template_form.channel.data = selected_template.channel
                template_form.subject.data = selected_template.subject or ""
                template_form.body.data = selected_template.body
                template_form.is_enabled.data = selected_template.is_enabled
        else:
            template_form.is_enabled.data = True

    templates = notification_service.list_templates(company_id=company_id)
    return render_template(
        "settings/notifications.html",
        config_form=config_form,
        template_form=template_form,
        templates=templates,
        available_variables=notification_service.available_variables(),
    )
