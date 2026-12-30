"""Fail-closed allocation using existing relations and validated reservation mirrors."""
from decimal import Decimal

from sqlalchemy import inspect, select

from app.extensions import db
from app.models.catalog_part import InventoryItem
from app.models.catalog_stock_movement import CatalogStockMovement
from app.models.inventory_reservation import InventoryReservation
from app.models.part_demand import PartDemand
from app.models.service_order import ServiceOrder
from app.models.service_order_item import ServiceOrderItem
from app.models.service_order_part_reservation import ServiceOrderPartReservation
from app.models.stock_issue import StockIssue
from app.models.stock_issue_item import StockIssueItem

from .exceptions import PartDemandValidationError


def _rows(model, *conditions):
    if not inspect(db.session.connection()).has_table(model.__tablename__):
        return []
    return list(db.session.scalars(select(model).where(*conditions)).all())


def _reservation_totals(product, *, company_id: int) -> tuple[dict[int, Decimal], set[int]]:
    """Return validated active reservation totals per service order.

    Canonical and legacy tables may contain mirrored ledger rows. Their totals
    are compared, never added together. Per-item quantities validate the
    order-level total but do not assign individual hold rows to positions.
    """
    canonical = _rows(ServiceOrderPartReservation,
        ServiceOrderPartReservation.part_id == product.id,
        ServiceOrderPartReservation.company_id == company_id,
        ServiceOrderPartReservation.is_active.is_(True),
        ServiceOrderPartReservation.status == "RESERVED")
    legacy = _rows(InventoryReservation,
        InventoryReservation.inventory_item_id == product.id,
        InventoryReservation.company_id == company_id,
        InventoryReservation.is_active.is_(True),
        InventoryReservation.status == "RESERVED")
    items = _rows(ServiceOrderItem,
        ServiceOrderItem.item_type == "PART",
        ServiceOrderItem.item_id == product.id,
        ServiceOrderItem.company_id == company_id,
        ServiceOrderItem.is_active.is_(True))

    canonical_by_order: dict[int, list[ServiceOrderPartReservation]] = {}
    legacy_by_order: dict[int, list[InventoryReservation]] = {}
    items_by_order: dict[int, list[ServiceOrderItem]] = {}
    for row in canonical:
        canonical_by_order.setdefault(row.service_order_id, []).append(row)
    for row in legacy:
        legacy_by_order.setdefault(row.service_order_id, []).append(row)
    for row in items:
        items_by_order.setdefault(row.service_order_id, []).append(row)

    order_ids = set(canonical_by_order) | set(legacy_by_order) | set(items_by_order)
    if not order_ids:
        return {}, set()
    orders = {row.id: row for row in db.session.scalars(select(ServiceOrder).where(
        ServiceOrder.id.in_(order_ids), ServiceOrder.company_id == company_id,
        ServiceOrder.is_active.is_(True))).all()}
    totals: dict[int, Decimal] = {}
    ambiguous_orders: set[int] = set()

    def checked_total(rows, order_id: int, expected_branch: int | None,
                      quantity_attribute: str) -> Decimal:
        total = Decimal("0")
        for row in rows:
            quantity = Decimal(getattr(row, quantity_attribute))
            if not quantity.is_finite() or quantity < 0:
                ambiguous_orders.add(order_id)
                continue
            if row.company_id != company_id or row.branch_id != expected_branch:
                ambiguous_orders.add(order_id)
            total += quantity
        return total

    for order_id in order_ids:
        order = orders.get(order_id)
        if (order is None or (product.branch_id is not None
                and order.branch_id not in {None, product.branch_id})):
            ambiguous_orders.add(order_id)
            continue
        canonical_rows = canonical_by_order.get(order_id, [])
        legacy_rows = legacy_by_order.get(order_id, [])
        item_rows = items_by_order.get(order_id, [])
        canonical_total = checked_total(canonical_rows, order_id, order.branch_id, "quantity")
        legacy_total = checked_total(legacy_rows, order_id, order.branch_id, "quantity")
        item_total = checked_total(item_rows, order_id, order.branch_id, "reserved_quantity")

        if canonical_rows and legacy_rows and canonical_total != legacy_total:
            ambiguous_orders.add(order_id)
        if canonical_rows:
            effective_total = canonical_total
        elif legacy_rows:
            effective_total = legacy_total
        else:
            effective_total = Decimal("0")
        if item_rows and item_total != effective_total:
            ambiguous_orders.add(order_id)
        totals[order_id] = effective_total

    return totals, ambiguous_orders


def context(demand):
    order = db.session.get(ServiceOrder, demand.service_order_id)
    product = db.session.get(InventoryItem, demand.inventory_item_id)
    if (order is None or not order.is_active or order.company_id != demand.company_id
            or order.branch_id != demand.branch_id or product is None or not product.is_active
            or product.company_id != demand.company_id
            or (order.branch_id is not None and product.branch_id not in {None, order.branch_id})):
        raise PartDemandValidationError("Niezgodna firma, oddział, zlecenie lub produkt zapotrzebowania. Wymagane uzgodnienie danych.")
    item = None
    if demand.service_order_item_id is not None:
        item = db.session.get(ServiceOrderItem, demand.service_order_item_id)
        if (item is None or not item.is_active or item.company_id != demand.company_id
                or item.branch_id != demand.branch_id or item.service_order_id != order.id
                or item.item_type != "PART" or item.item_id != product.id):
            raise PartDemandValidationError("Pozycja zapotrzebowania nie jest zgodna ze zleceniem, produktem, firmą, oddziałem lub typem. Wymagane uzgodnienie danych.")
    return order, product, item


def allocation(demand):
    """Resolve one demand through its optional order-item identity.

    Reservation rows have no order-item FK. Their aggregate is checked against
    all matching order-item balances; a demand receives only its explicitly
    linked item's balance. Legacy and canonical rows count once only if totals
    match, and both are independently validated against the order-item total.
    """
    order, product, item = context(demand)
    competing_demands = demands_for(order.id, product.id, demand.company_id,
        service_order_item_id=item.id if item is not None else None,
        exclude_id=demand.id)
    if competing_demands:
        raise PartDemandValidationError("Niejednoznaczna alokacja: kilka zapotrzebowań dla tej samej pozycji zlecenia. Wymagane ręczne uzgodnienie.")
    items = _rows(ServiceOrderItem, ServiceOrderItem.service_order_id == order.id,
        ServiceOrderItem.item_id == product.id, ServiceOrderItem.item_type == "PART",
        ServiceOrderItem.company_id == demand.company_id, ServiceOrderItem.is_active.is_(True))
    if item is not None and not any(row.id == item.id for row in items):
        raise PartDemandValidationError("Pozycja zapotrzebowania nie występuje w aktywnych pozycjach zlecenia.")
    if item is None and items:
        raise PartDemandValidationError("Niejednoznaczna alokacja pozycji zlecenia. Wskaż pozycję dla tego zapotrzebowania.")
    reservation_totals, ambiguous_orders = _reservation_totals(product, company_id=demand.company_id)
    if order.id in ambiguous_orders:
        raise PartDemandValidationError("Niejednoznaczna alokacja rezerwacji: aktywna ilość nie ma zgodnego potwierdzenia w rezerwacjach i pozycjach zlecenia. Wymagane uzgodnienie.")
    hold_total = reservation_totals.get(order.id, Decimal("0"))
    if hold_total:
        old_movements = _rows(CatalogStockMovement,
            CatalogStockMovement.company_id == demand.company_id,
            CatalogStockMovement.part_id == product.id,
            CatalogStockMovement.reference_type == "SERVICE_ORDER",
            CatalogStockMovement.reference_id == str(order.id),
            CatalogStockMovement.movement_type == "RESERVATION",
            CatalogStockMovement.stock_before != CatalogStockMovement.stock_after)
        if old_movements:
            raise PartDemandValidationError("Historyczna rezerwacja zmieniała stan fizyczny. Wymagane ręczne uzgodnienie przed realizacją.")
    reserved = Decimal(item.reserved_quantity) if item is not None else hold_total
    used = Decimal("0")
    if inspect(db.session.connection()).has_table(StockIssueItem.__tablename__):
        lines = db.session.execute(select(StockIssueItem, StockIssue).join(StockIssue).where(
            StockIssue.service_order_id == order.id, StockIssue.company_id == demand.company_id,
            StockIssue.status == "POSTED", StockIssue.is_active.is_(True),
            StockIssueItem.inventory_item_id == product.id, StockIssueItem.is_active.is_(True))).all()
        for line, issue in lines:
            if issue.branch_id != demand.branch_id:
                raise PartDemandValidationError("Niejednoznaczna alokacja zużycia RW. Wymagane uzgodnienie.")
            if line.part_demand_id is not None:
                linked_demand = db.session.get(PartDemand, line.part_demand_id)
                if (linked_demand is None or linked_demand.company_id != demand.company_id
                        or linked_demand.service_order_id != order.id
                        or linked_demand.inventory_item_id != product.id
                        or linked_demand.service_order_item_id != line.service_order_item_id):
                    raise PartDemandValidationError("Powiązanie zapotrzebowania w RW jest niespójne. Wymagane uzgodnienie.")
                context(linked_demand)
                demands_for(order.id, product.id, demand.company_id,
                    service_order_item_id=linked_demand.service_order_item_id,
                    exclude_id=linked_demand.id)
                if linked_demand.id == demand.id:
                    if item is None and line.service_order_item_id is not None:
                        raise PartDemandValidationError("Powiązanie pozycji zapotrzebowania w RW jest niespójne.")
                    used += Decimal(line.quantity_issued)
                elif item is not None and line.service_order_item_id == item.id:
                    raise PartDemandValidationError("Niejednoznaczna alokacja zużycia RW dla tej pozycji.")
                continue
            if line.service_order_item_id is None:
                raise PartDemandValidationError("Zużycie RW bez powiązania z pozycją lub zapotrzebowaniem wymaga uzgodnienia.")
            if item is None or line.service_order_item_id != item.id:
                continue
            if demand.id is None:
                raise PartDemandValidationError("Istnieje zużycie RW bez zapotrzebowania. Nie można przypisać go automatycznie.")
            # The demand-to-item FK is unique for this allocation, so the RW's
            # explicit item FK safely attributes legacy lines without demand_id.
            used += Decimal(line.quantity_issued)
    if item is not None and Decimal(item.used_quantity) != used:
        raise PartDemandValidationError("Zużycie pozycji nie ma zgodnego potwierdzenia w zaksięgowanym RW.")
    return item, reserved, used


def demands_for(order_id, product_id, company_id, *, service_order_item_id=None,
                exclude_id=None, allow_existing=False):
    item_condition = (PartDemand.service_order_item_id.is_(None)
        if service_order_item_id is None
        else PartDemand.service_order_item_id == service_order_item_id)
    rows = _rows(PartDemand, PartDemand.service_order_id == order_id,
        PartDemand.inventory_item_id == product_id, PartDemand.company_id == company_id,
        item_condition,
        PartDemand.is_active.is_(True), PartDemand.status != "CANCELLED")
    rows = [row for row in rows if row.id != exclude_id]
    if len(rows) > 1 or (rows and not allow_existing):
        raise PartDemandValidationError("Niejednoznaczna alokacja: kilka zapotrzebowań dla tej samej pozycji zlecenia. Wymagane ręczne uzgodnienie.")
    return rows


def missing(requested, reserved, used):
    return max(Decimal("0"), Decimal(requested) - reserved - used)


def validate_status(status, missing_quantity):
    if status == "DELIVERED" and missing_quantity > 0:
        raise PartDemandValidationError("Status Zaspokojone wymaga braku 0 potwierdzonego rezerwacją lub zużyciem RW; samo PZ nie wystarcza.")


def for_item(item):
    # Include foreign-company/wrong-order backlinks so they cannot be silently skipped.
    rows = _rows(PartDemand, PartDemand.service_order_item_id == item.id,
        PartDemand.is_active.is_(True), PartDemand.status != "CANCELLED")
    related = _rows(PartDemand, PartDemand.service_order_id == item.service_order_id,
        PartDemand.inventory_item_id == item.item_id, PartDemand.company_id == item.company_id,
        PartDemand.is_active.is_(True), PartDemand.status != "CANCELLED") if item.item_type == "PART" else []
    result = {row.id: row for row in rows + related}
    for row in result.values():
        allocation(row)
    return list(result.values())


def synchronize(demand, actor_id):
    _, reserved, used = allocation(demand)
    demand.reserved_quantity = reserved
    demand.missing_quantity = missing(demand.requested_quantity, reserved, used)
    # A formerly satisfied need becomes open again on release. Do not mark PZ
    # or ordinary sync as delivered automatically.
    if demand.status == "DELIVERED" and demand.missing_quantity > 0:
        demand.status = "TO_ORDER"
    validate_status(demand.status, demand.missing_quantity)
    demand.updated_by = actor_id


def synchronize_item_demands(item, actor_id):
    """Validate the item's allocation context and sync only explicitly linked demands."""
    demands = for_item(item)
    for demand in demands:
        if demand.service_order_item_id == item.id:
            synchronize(demand, actor_id)


def stock_coverage(product, *, company_id, demand=None):
    """Informational free physical stock, separate from a committed hold."""
    order_holds, ambiguous_orders = _reservation_totals(product, company_id=company_id)
    if ambiguous_orders:
        return {"available": None, "total_reserved": None, "ambiguous": True}
    total = sum(order_holds.values(), Decimal("0"))
    own = Decimal("0")
    if demand is not None and demand.service_order_id in order_holds:
        own = order_holds[demand.service_order_id]
    return {"available": max(Decimal("0"), Decimal(product.current_stock) - total),
        "total_reserved": total, "own_reserved": own, "ambiguous": False}