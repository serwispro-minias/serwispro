from __future__ import annotations

from decimal import Decimal

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.core.security import current_company_id

from . import bp, consistency
from .exceptions import (
    PartDemandNotFoundError,
    PartDemandPermissionError,
    PartDemandValidationError,
)
from .forms import PartDemandFilterForm, PartDemandForm, PartDemandFulfillForm, PartDemandStatusForm
from .service import PartDemandService

service = PartDemandService()


def _company_id() -> int:
    return current_company_id(current_user)


def _branch_id() -> int | None:
    return getattr(current_user, "branch_id", None)


def _prepare_filter_form(form: PartDemandFilterForm, *, company_id: int) -> None:
    form.status.choices = [("", "Wszystkie")] + service.get_status_choices()
    form.priority.choices = [("", "Wszystkie")] + service.get_priority_choices()
    form.branch_id.choices = service.list_branch_choices(company_id=company_id)
    form.inventory_item_id.choices = service.list_part_choices(company_id=company_id)


def _selection_context(*, order_id, item_id, company_id, branch_id, actor):
    order = item = part = None
    if item_id is not None:
        if order_id is None:
            raise PartDemandValidationError("Kontekst pozycji wymaga identyfikatora zlecenia.")
        item, part = service.get_item_selection(
            item_id=item_id,
            order_id=order_id,
            company_id=company_id,
            branch_scope_id=branch_id,
            actor=actor,
        )
        order = service.get_order_selection(
            order_id=order_id, company_id=company_id, branch_scope_id=branch_id, actor=actor
        )
    elif order_id is not None:
        order = service.get_order_selection(
            order_id=order_id, company_id=company_id, branch_scope_id=branch_id, actor=actor
        )
    return order, item, part


def _form_display_state(form, *, company_id, branch_id, actor, demand=None):
    requested = form.requested_quantity.data or Decimal("0")
    try:
        metrics = service.selection_metrics(
            order_id=form.service_order_id.data,
            product_id=form.inventory_item_id.data,
            item_id=form.service_order_item_id.data,
            demand=demand,
            requested=requested,
            company_id=company_id,
            branch_scope_id=branch_id,
            actor=actor,
        )
    except (PartDemandPermissionError, PartDemandNotFoundError, PartDemandValidationError):
        metrics = {
            "reserved": Decimal("0"),
            "used": Decimal("0"),
            "missing": requested,
            "stock": None,
            "available": None,
            "coverage_ambiguous": True,
            "allocation_ambiguous": True,
            "stock_ambiguous": True,
        }
    return {
        "reserved_display": (
            "Wymaga uzgodnienia"
            if metrics["allocation_ambiguous"]
            else f"{metrics['reserved']:.3f}"
        ),
        "missing_display": (
            "Wymaga uzgodnienia" if metrics["allocation_ambiguous"] else f"{metrics['missing']:.3f}"
        ),
        "stock_display": "—" if metrics["stock"] is None else f"{metrics['stock']:.3f}",
        "available_display": (
            "Wymaga uzgodnienia"
            if metrics["stock_ambiguous"]
            else ("—" if metrics["available"] is None else f"{metrics['available']:.3f}")
        ),
        "reserved_value": "" if metrics["allocation_ambiguous"] else str(metrics["reserved"]),
        "used_value": str(metrics["used"]),
        "allocation_ambiguous": metrics["allocation_ambiguous"],
        "availability_ambiguous": metrics["stock_ambiguous"],
    }


def _position_options(*, order_id, product_id, selected_id, company_id, branch_id, actor):
    if not order_id:
        return []
    try:
        rows = service.list_order_item_options(
            order_id=order_id,
            product_id=product_id,
            company_id=company_id,
            branch_scope_id=branch_id,
            actor=actor,
        )
    except (PartDemandPermissionError, PartDemandNotFoundError):
        return []
    options = []
    for item, part in rows:
        try:
            metrics = service.selection_metrics(
                order_id=order_id,
                product_id=part.id,
                item_id=item.id,
                company_id=company_id,
                branch_scope_id=branch_id,
                actor=actor,
            )
        except PartDemandValidationError:
            metrics = {
                "reserved": None,
                "used": None,
                "available": None,
                "allocation_ambiguous": True,
                "stock_ambiguous": True,
            }
        reserved_label = (
            "Wymaga uzgodnienia"
            if metrics["allocation_ambiguous"]
            else f"{metrics['reserved']:.3f}"
        )
        available_label = (
            "Wymaga uzgodnienia"
            if metrics["stock_ambiguous"]
            else ("—" if metrics["available"] is None else f"{metrics['available']:.3f}")
        )
        options.append(
            {
                "id": item.id,
                "product_id": part.id,
                "code": part.code,
                "name": part.name,
                "barcode": part.barcode,
                "quantity": str(item.quantity),
                "label": (
                    f"{part.code} | {part.name} | ilość: {item.quantity} | "
                    f"rezerwacja rzeczywista: {reserved_label} | stan: {Decimal(part.current_stock):.3f} | "
                    f"dostępne: {available_label}"
                ),
                "selected": item.id == selected_id,
                "stock": str(part.current_stock),
                "reserved": "" if metrics["reserved"] is None else str(metrics["reserved"]),
                "used": "" if metrics["used"] is None else str(metrics["used"]),
                "available": "" if metrics["available"] is None else str(metrics["available"]),
                "allocation_ambiguous": metrics["allocation_ambiguous"],
                "availability_ambiguous": metrics["stock_ambiguous"],
            }
        )
    return options


@bp.route("/search/orders")
@login_required
def search_orders():
    company_id = _company_id()
    if company_id is None:
        abort(404)
    try:
        rows = service.search_orders(
            query_text=request.args.get("q", ""),
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except PartDemandPermissionError:
        abort(403)
    return jsonify(
        {
            "items": [
                {
                    "id": row.id,
                    "code": row.order_number,
                    "name": " | ".join(
                        filter(None, [row.intake_serial_number, row.external_reference])
                    ),
                    "display": " | ".join(
                        filter(
                            None,
                            [row.order_number, row.intake_serial_number, row.external_reference],
                        )
                    ),
                }
                for row in rows
            ]
        }
    )


@bp.route("/search/parts")
@login_required
def search_parts():
    company_id = _company_id()
    if company_id is None:
        abort(404)
    try:
        rows = service.search_parts(
            query_text=request.args.get("q", ""),
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except PartDemandPermissionError:
        abort(403)
    items = []
    order_id = request.args.get("order_id", type=int)
    item_id = request.args.get("service_order_item_id", type=int)
    for row in rows:
        try:
            metrics = service.selection_metrics(
                order_id=order_id,
                product_id=row.id,
                item_id=item_id,
                company_id=company_id,
                branch_scope_id=_branch_id(),
                actor=current_user,
            )
        except PartDemandPermissionError:
            abort(403)
        except (PartDemandNotFoundError, PartDemandValidationError):
            metrics = {
                "reserved": None,
                "used": None,
                "available": None,
                "stock": Decimal(row.current_stock),
                "coverage_ambiguous": True,
                "allocation_ambiguous": True,
                "stock_ambiguous": True,
            }
        items.append(
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "barcode": row.barcode,
                "current_stock": str(row.current_stock),
                "reserved_quantity": (
                    None if metrics["reserved"] is None else str(metrics["reserved"])
                ),
                "used_quantity": str(metrics["used"]),
                "total_reserved": (
                    None
                    if metrics.get("total_reserved") is None
                    else str(metrics["total_reserved"])
                ),
                "available_quantity": (
                    None if metrics["available"] is None else str(metrics["available"])
                ),
                "availability_ambiguous": metrics["stock_ambiguous"],
                "allocation_ambiguous": metrics["allocation_ambiguous"],
                "missing_quantity": str(metrics["missing"]),
            }
        )
    return jsonify({"items": items})


@bp.route("/search/order-items")
@login_required
def search_order_items():
    company_id = _company_id()
    if company_id is None:
        abort(404)
    order_id = request.args.get("order_id", type=int)
    product_id = request.args.get("product_id", type=int)
    if not order_id:
        return jsonify({"items": []})
    if not request.args.get("q", "").strip():
        try:
            rows = service.list_order_item_options(
                order_id=order_id,
                product_id=product_id,
                company_id=company_id,
                branch_scope_id=_branch_id(),
                actor=current_user,
            )
        except PartDemandPermissionError:
            abort(403)
        except PartDemandNotFoundError:
            abort(404)
        options = _position_options(
            order_id=order_id,
            product_id=product_id,
            selected_id=None,
            company_id=company_id,
            branch_id=_branch_id(),
            actor=current_user,
        )
        return jsonify(
            {
                "items": [
                    {
                        "id": option["id"],
                        "product_id": option["product_id"],
                        "code": option["code"],
                        "name": option["name"],
                        "quantity": option["quantity"],
                        "reserved_quantity": option["reserved"] or None,
                        "used_quantity": option["used"] or None,
                        "available_quantity": option["available"] or None,
                        "availability_ambiguous": option["availability_ambiguous"],
                        "allocation_ambiguous": option["allocation_ambiguous"],
                        "barcode": option["barcode"],
                        "current_stock": option["stock"],
                        "display": option["label"],
                    }
                    for option in options
                ]
            }
        )
    try:
        if not product_id:
            return jsonify({"items": []})
        rows = service.search_order_items(
            order_id=order_id,
            product_id=product_id,
            query_text=request.args.get("q", ""),
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except PartDemandPermissionError:
        abort(403)
    except PartDemandNotFoundError:
        abort(404)
    return jsonify(
        {
            "items": [
                {
                    "id": item.id,
                    "code": part.code,
                    "name": part.name,
                    "display": f"{part.code} | {part.name} | ilość: {item.quantity}",
                }
                for item, part in rows
            ]
        }
    )


@bp.route("/", methods=["GET"])
@login_required
def index():
    company_id = _company_id()
    if company_id is None:
        abort(404)

    form = PartDemandFilterForm(request.args, meta={"csrf": False})
    _prepare_filter_form(form, company_id=company_id)

    selected_status = (request.args.get("status") or "").strip() or None
    selected_priority = (request.args.get("priority") or "").strip() or None
    selected_order_id = request.args.get("order_id", type=int)
    selected_branch_id = request.args.get("branch_id", type=int)
    selected_part_id = request.args.get("inventory_item_id", type=int)
    query_text = (request.args.get("q") or "").strip() or None

    if selected_branch_id in (None, 0):
        selected_branch_id = None
    if selected_part_id in (None, 0):
        selected_part_id = None

    try:
        rows = service.list_demands(
            company_id=company_id,
            actor=current_user,
            branch_scope_id=_branch_id(),
            status=selected_status,
            priority=selected_priority,
            branch_filter_id=selected_branch_id,
            order_id=selected_order_id,
            inventory_item_id=selected_part_id,
            expected_date_from=form.expected_date_from.data,
            expected_date_to=form.expected_date_to.data,
            query_text=query_text,
        )
    except PartDemandPermissionError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("dashboard.index"))

    coverage_by_demand = {}
    for row in rows:
        coverage = consistency.stock_coverage(row.inventory_item, company_id=company_id, demand=row)
        coverage_by_demand[row.id] = coverage

    return render_template(
        "part_demands/index.html",
        demands=rows,
        filter_form=form,
        status_labels=service.get_status_labels(),
        priority_labels=service.get_priority_labels(),
        coverage_by_demand=coverage_by_demand,
    )


@bp.route("/grouped", methods=["GET"])
@login_required
def grouped():
    company_id = _company_id()
    if company_id is None:
        abort(404)

    form = PartDemandFilterForm(request.args, meta={"csrf": False})
    _prepare_filter_form(form, company_id=company_id)

    selected_status = (request.args.get("status") or "").strip() or None
    selected_priority = (request.args.get("priority") or "").strip() or None
    selected_branch_id = request.args.get("branch_id", type=int)
    if selected_branch_id in (None, 0):
        selected_branch_id = None

    try:
        rows = service.list_grouped(
            company_id=company_id,
            actor=current_user,
            branch_scope_id=_branch_id(),
            status=selected_status,
            priority=selected_priority,
            branch_filter_id=selected_branch_id,
            expected_date_from=form.expected_date_from.data,
            expected_date_to=form.expected_date_to.data,
        )
    except PartDemandPermissionError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("dashboard.index"))

    return render_template("part_demands/grouped.html", grouped_rows=rows, filter_form=form)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    company_id = _company_id()
    if company_id is None:
        abort(404)

    form = PartDemandForm()
    fixed_order_id = request.args.get("order_id", type=int)
    fixed_item_id = request.args.get("service_order_item_id", type=int)
    try:
        order, item, part = _selection_context(
            order_id=fixed_order_id,
            item_id=fixed_item_id,
            company_id=company_id,
            branch_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandPermissionError, PartDemandNotFoundError, PartDemandValidationError):
        abort(404)
    if request.method == "GET" and order is not None:
        form.service_order_id.data = order.id
        form.service_order_query.data = order.order_number
        if item is None:
            initial_options = _position_options(
                order_id=order.id,
                product_id=None,
                selected_id=None,
                company_id=company_id,
                branch_id=_branch_id(),
                actor=current_user,
            )
            if len(initial_options) == 1:
                form.service_order_item_id.data = initial_options[0]["id"]
                form.inventory_item_id.data = initial_options[0]["product_id"]
                item, part = service.get_item_selection(
                    item_id=initial_options[0]["id"],
                    order_id=order.id,
                    company_id=company_id,
                    branch_scope_id=_branch_id(),
                    actor=current_user,
                )
                form.inventory_item_query.data = f"{part.code} | {part.name}" + (
                    f" | EAN {part.barcode}" if part.barcode else ""
                )
                form.service_order_item_query.data = initial_options[0]["label"]
    if request.method == "GET" and item is not None and part is not None:
        form.service_order_item_id.data = item.id
        form.service_order_item_query.data = f"{part.code} | {part.name} | pozycja {item.id}"
        form.inventory_item_id.data = part.id
        form.inventory_item_query.data = f"{part.code} | {part.name}" + (
            f" | EAN {part.barcode}" if part.barcode else ""
        )
    context_mismatch = bool(
        form.is_submitted()
        and (
            (fixed_order_id and form.service_order_id.data != fixed_order_id)
            or (fixed_item_id and form.service_order_item_id.data != fixed_item_id)
        )
    )
    valid_form = form.validate_on_submit()
    if context_mismatch:
        form.service_order_id.errors.append(
            "Zlecenie lub pozycja jest zablokowana przez kontekst formularza."
        )

    if valid_form and not context_mismatch:
        try:
            row = service.create_demand(
                data=dict(form.data),
                company_id=company_id,
                branch_scope_id=_branch_id(),
                actor=current_user,
            )
        except (PartDemandValidationError, PartDemandPermissionError) as exc:
            flash(str(exc), "danger")
        else:
            flash("Zapotrzebowanie zostało utworzone.", "success")
            return redirect(url_for("part_demands.details", demand_id=row.id))

    action_args = {}
    if fixed_order_id:
        action_args["order_id"] = fixed_order_id
    if fixed_item_id:
        action_args["service_order_item_id"] = fixed_item_id
    selected_display = _form_display_state(
        form, company_id=company_id, branch_id=_branch_id(), actor=current_user
    )
    selected_display["position_options"] = _position_options(
        order_id=form.service_order_id.data,
        product_id=form.inventory_item_id.data,
        selected_id=(
            form.service_order_item_id.data
            if (form.service_order_item_id.data or request.method == "POST")
            else (item.id if item else None)
        ),
        company_id=company_id,
        branch_id=_branch_id(),
        actor=current_user,
    )
    return render_template(
        "part_demands/form.html",
        form=form,
        title="Nowe zapotrzebowanie",
        fixed_order=bool(fixed_order_id),
        fixed_item=bool(fixed_item_id),
        order_action=url_for("part_demands.create", **action_args),
        **selected_display,
    )


@bp.route("/<int:demand_id>", methods=["GET"])
@login_required
def details(demand_id: int):
    company_id = _company_id()
    if company_id is None:
        abort(404)

    try:
        row = service.get_demand(
            demand_id=demand_id,
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandNotFoundError, PartDemandPermissionError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("part_demands.index"))
    stock_coverage = consistency.stock_coverage(
        row.inventory_item, company_id=company_id, demand=row
    )

    status_form = PartDemandStatusForm()
    status_form.status.data = row.status
    status_form.expected_date.data = row.expected_date
    fulfill_form = PartDemandFulfillForm()
    fulfill_form.reserve_quantity.data = row.missing_quantity or Decimal("0.001")

    technician = None
    for action in reversed(row.service_order.actions):
        if action.technician is not None:
            technician = action.technician
            break

    return render_template(
        "part_demands/details.html",
        demand=row,
        status_form=status_form,
        fulfill_form=fulfill_form,
        technician=technician,
        status_labels=service.get_status_labels(),
        priority_labels=service.get_priority_labels(),
        stock_coverage=stock_coverage,
    )


@bp.route("/<int:demand_id>/edit", methods=["GET", "POST"])
@login_required
def edit(demand_id: int):
    company_id = _company_id()
    if company_id is None:
        abort(404)

    try:
        row = service.get_demand(
            demand_id=demand_id,
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandNotFoundError, PartDemandPermissionError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("part_demands.index"))

    form = PartDemandForm(obj=row)
    try:
        order, item, part = _selection_context(
            order_id=row.service_order_id,
            item_id=row.service_order_item_id,
            company_id=company_id,
            branch_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandPermissionError, PartDemandNotFoundError, PartDemandValidationError):
        flash("Powiązania zapotrzebowania wymagają uzgodnienia.", "danger")
        return redirect(url_for("part_demands.details", demand_id=demand_id))
    form.service_order_query.data = order.order_number
    if item is not None and part is not None:
        form.service_order_item_query.data = f"{part.code} | {part.name} | pozycja {item.id}"
        form.inventory_item_query.data = f"{part.code} | {part.name}" + (
            f" | EAN {part.barcode}" if part.barcode else ""
        )
    else:
        selected_part = service.repository.get_part(
            part_id=row.inventory_item_id, company_id=company_id, branch_id=row.branch_id
        )
        if selected_part is not None:
            form.inventory_item_query.data = f"{selected_part.code} | {selected_part.name}" + (
                f" | EAN {selected_part.barcode}" if selected_part.barcode else ""
            )

    if form.validate_on_submit():
        try:
            service.update_demand(
                demand_id=demand_id,
                data=dict(form.data),
                company_id=company_id,
                branch_scope_id=_branch_id(),
                actor=current_user,
            )
        except (PartDemandValidationError, PartDemandPermissionError) as exc:
            flash(str(exc), "danger")
        else:
            flash("Zapotrzebowanie zostało zaktualizowane.", "success")
            return redirect(url_for("part_demands.details", demand_id=demand_id))

    metrics = _form_display_state(
        form, company_id=company_id, branch_id=_branch_id(), actor=current_user, demand=row
    )
    metrics["position_options"] = _position_options(
        order_id=row.service_order_id,
        product_id=row.inventory_item_id,
        selected_id=row.service_order_item_id,
        company_id=company_id,
        branch_id=_branch_id(),
        actor=current_user,
    )
    return render_template(
        "part_demands/form.html",
        form=form,
        title="Edycja zapotrzebowania",
        fixed_order=True,
        fixed_item=bool(row.service_order_item_id),
        locked=True,
        preserve_item_selection=True,
        **metrics,
        order_action=url_for(
            "part_demands.edit",
            demand_id=demand_id,
            order_id=row.service_order_id,
            **(
                {"service_order_item_id": row.service_order_item_id}
                if row.service_order_item_id
                else {}
            ),
        ),
    )


@bp.route("/<int:demand_id>/status", methods=["POST"])
@login_required
def change_status(demand_id: int):
    company_id = _company_id()
    if company_id is None:
        abort(404)

    form = PartDemandStatusForm()
    if not form.validate_on_submit():
        flash("Nie udało się zaktualizować statusu.", "danger")
        return redirect(url_for("part_demands.details", demand_id=demand_id))

    try:
        row = service.get_demand(
            demand_id=demand_id,
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
        service.update_demand(
            demand_id=demand_id,
            data={
                "service_order_id": row.service_order_id,
                "service_order_item_id": row.service_order_item_id,
                "inventory_item_id": row.inventory_item_id,
                "requested_quantity": row.requested_quantity,
                "reserved_quantity": row.reserved_quantity,
                "missing_quantity": row.missing_quantity,
                "status": form.status.data,
                "priority": row.priority,
                "expected_date": form.expected_date.data,
                "notes": form.notes.data or row.notes,
            },
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandNotFoundError, PartDemandValidationError, PartDemandPermissionError) as exc:
        flash(str(exc), "danger")
    else:
        flash("Status zapotrzebowania zaktualizowany.", "success")

    return redirect(url_for("part_demands.details", demand_id=demand_id))


@bp.route("/<int:demand_id>/fulfill", methods=["POST"])
@login_required
def fulfill(demand_id: int):
    company_id = _company_id()
    if company_id is None:
        abort(404)

    form = PartDemandFulfillForm()
    if not form.validate_on_submit():
        flash("Nie udało się zrealizować zapotrzebowania.", "danger")
        return redirect(url_for("part_demands.details", demand_id=demand_id))

    try:
        service.fulfill_demand(
            demand_id=demand_id,
            reserve_quantity=Decimal(form.reserve_quantity.data),
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandNotFoundError, PartDemandValidationError, PartDemandPermissionError) as exc:
        flash(str(exc), "danger")
    else:
        flash("Zapotrzebowanie zostało zrealizowane i przypisane do zlecenia.", "success")

    return redirect(url_for("part_demands.details", demand_id=demand_id))


@bp.route("/<int:demand_id>/delete", methods=["POST"])
@login_required
def delete(demand_id: int):
    company_id = _company_id()
    if company_id is None:
        abort(404)

    try:
        service.delete_demand(
            demand_id=demand_id,
            company_id=company_id,
            branch_scope_id=_branch_id(),
            actor=current_user,
        )
    except (PartDemandNotFoundError, PartDemandPermissionError) as exc:
        flash(str(exc), "danger")
    else:
        flash("Zapotrzebowanie usunięte.", "success")

    return redirect(url_for("part_demands.index"))
