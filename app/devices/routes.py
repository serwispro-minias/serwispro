from __future__ import annotations

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.security import current_company_id
from app.models.service_order import SERVICE_ORDER_STATUS_BADGE_CLASSES, SERVICE_ORDER_STATUS_LABELS

from . import bp
from .exceptions import DeviceNotFoundError, DeviceValidationError
from .forms import DeviceForm
from .repository import DeviceRepository
from .service import DeviceService

service = DeviceService(DeviceRepository())


def _company_id() -> int:
    return current_company_id(current_user)


@bp.route("/", methods=["GET"])
@login_required
def index():
    """Display searchable and paginated devices list."""

    page = request.args.get("page", 1, type=int)
    query = request.args.get("q", "", type=str)
    per_page = 20
    company_id = _company_id()

    if query:
        devices = service.search_devices(
            query=query,
            page=page,
            per_page=per_page,
            company_id=company_id,
            unassigned_only=False,
        )
    else:
        devices = service.list_devices(
            page=page,
            per_page=per_page,
            company_id=company_id,
            unassigned_only=False,
        )

    return render_template("devices/index.html", devices=devices, q=query)


@bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    """Create a new device."""

    form = DeviceForm()

    if form.validate_on_submit():
        try:
            device = service.create_device(form.data, company_id=_company_id())
            flash("Urzadzenie zostalo utworzone.", "success")
            return redirect(url_for("devices.details", device_id=device.id))
        except DeviceValidationError as exc:
            flash(str(exc), "danger")

    return render_template("devices/form.html", form=form, title="Dodaj urzadzenie", device=None)


@bp.route("/<int:device_id>/edit", methods=["GET", "POST"])
@login_required
def edit(device_id: int):
    """Edit an existing device."""

    device = service.get_device(device_id, company_id=_company_id())
    if device is None:
        flash("Nie znaleziono urzadzenia.", "danger")
        return redirect(url_for("devices.index"))
    form = DeviceForm(obj=device)

    if form.validate_on_submit():
        try:
            service.update_device(
                device_id, form.data, company_id=_company_id(), allow_assigned=True
            )
            flash("Dane urzadzenia zostaly zaktualizowane.", "success")
            return redirect(url_for("devices.details", device_id=device_id))
        except DeviceValidationError as exc:
            flash(str(exc), "danger")

    return render_template("devices/form.html", form=form, title="Edytuj urzadzenie", device=device)


@bp.route("/<int:device_id>")
@login_required
def details(device_id: int):
    """Display details page for selected device."""

    device = service.get_device(device_id, company_id=_company_id())
    if device is None:
        flash("Nie znaleziono urzadzenia.", "danger")
        return redirect(url_for("devices.index"))

    active_tab = (request.args.get("tab") or "details").strip().lower()
    if active_tab not in {"details", "history"}:
        active_tab = "details"

    history_q = (request.args.get("history_q") or "").strip()
    history = service.get_repair_history_context(
        device_id=device.id,
        company_id=_company_id(),
        branch_id=getattr(current_user, "branch_id", None),
        query_text=history_q,
    )

    return render_template(
        "devices/details.html",
        device=device,
        active_tab=active_tab,
        history_q=history_q,
        history_rows=history["rows"],
        history_summary=history["summary"],
        history_technician_map=history["technician_map"],
        status_labels=SERVICE_ORDER_STATUS_LABELS,
        status_badges=SERVICE_ORDER_STATUS_BADGE_CLASSES,
    )


@bp.route("/<int:device_id>/delete", methods=["POST"])
@login_required
def delete(device_id: int):
    """Soft delete selected device."""

    try:
        service.delete_device(device_id, company_id=_company_id())
        flash("Urzadzenie zostalo usuniete.", "success")
    except DeviceNotFoundError:
        flash("Nie znaleziono urzadzenia.", "danger")
    except DeviceValidationError as exc:
        flash(str(exc), "warning")

    return redirect(url_for("devices.index"))
