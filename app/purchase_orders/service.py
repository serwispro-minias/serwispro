from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.catalog_part import CatalogPart
from app.models.catalog_supplier import CatalogSupplier
from app.models.part_demand import PartDemand, PartDemandStatusEnum
from app.models.purchase_order import PurchaseOrder, PurchaseOrderStatusEnum
from app.models.purchase_order_demand_link import PurchaseOrderDemandLink
from app.models.purchase_order_history import PurchaseOrderHistory
from app.models.purchase_order_item import PurchaseOrderItem
from app.utils.contextual_search import contextual_search

from .exceptions import (
    PurchaseOrderNotFoundError,
    PurchaseOrderPermissionError,
    PurchaseOrderValidationError,
)


class PurchaseOrderService:
    _STATUS_TRANSITIONS = {
        PurchaseOrderStatusEnum.DRAFT.value: {PurchaseOrderStatusEnum.SENT.value, PurchaseOrderStatusEnum.CANCELLED.value},
        PurchaseOrderStatusEnum.SENT.value: {PurchaseOrderStatusEnum.CONFIRMED.value, PurchaseOrderStatusEnum.CANCELLED.value},
        PurchaseOrderStatusEnum.CONFIRMED.value: {PurchaseOrderStatusEnum.PARTIAL.value, PurchaseOrderStatusEnum.COMPLETED.value, PurchaseOrderStatusEnum.CANCELLED.value},
        PurchaseOrderStatusEnum.PARTIAL.value: {PurchaseOrderStatusEnum.PARTIAL.value, PurchaseOrderStatusEnum.COMPLETED.value, PurchaseOrderStatusEnum.CANCELLED.value},
        PurchaseOrderStatusEnum.COMPLETED.value: set(),
        PurchaseOrderStatusEnum.CANCELLED.value: set(),
    }

    def list_orders(self, *, company_id: int, branch_id: int | None, actor, status=None, supplier_id=None, date_from=None, date_to=None, po_number=None, part_id=None, created_by=None):
        self._assert_view(actor)
        query = select(PurchaseOrder).options(selectinload(PurchaseOrder.supplier), selectinload(PurchaseOrder.items)).where(PurchaseOrder.company_id == company_id).where(PurchaseOrder.is_active.is_(True))
        if branch_id is not None and not self._is_admin(actor):
            query = query.where(or_(PurchaseOrder.branch_id == branch_id, PurchaseOrder.branch_id.is_(None)))
        if status:
            query = query.where(PurchaseOrder.status == status)
        if supplier_id:
            query = query.where(PurchaseOrder.supplier_id == supplier_id)
        if date_from:
            query = query.where(PurchaseOrder.order_date >= date_from)
        if date_to:
            query = query.where(PurchaseOrder.order_date <= date_to)
        if po_number:
            query = query.join(PurchaseOrder.supplier).where(
                contextual_search(PurchaseOrder.po_number, CatalogSupplier.code, CatalogSupplier.name, CatalogSupplier.tax_id, query=po_number)
            )
        if created_by:
            query = query.where(PurchaseOrder.created_by == created_by)
        if part_id:
            query = query.join(PurchaseOrderItem).where(PurchaseOrderItem.part_id == part_id)
        return list(db.session.scalars(query.order_by(PurchaseOrder.order_date.desc(), PurchaseOrder.id.desc())).unique().all())

    def get_order(self, *, order_id: int, company_id: int, branch_id: int | None, actor) -> PurchaseOrder:
        self._assert_view(actor)
        query = select(PurchaseOrder).options(selectinload(PurchaseOrder.supplier), selectinload(PurchaseOrder.items).selectinload(PurchaseOrderItem.part), selectinload(PurchaseOrder.items).selectinload(PurchaseOrderItem.demand_links).selectinload(PurchaseOrderDemandLink.demand), selectinload(PurchaseOrder.history)).where(PurchaseOrder.id == order_id, PurchaseOrder.company_id == company_id, PurchaseOrder.is_active.is_(True))
        if branch_id is not None and not self._is_admin(actor):
            query = query.where(or_(PurchaseOrder.branch_id == branch_id, PurchaseOrder.branch_id.is_(None)))
        row = db.session.scalar(query)
        if row is None:
            raise PurchaseOrderNotFoundError("Nie znaleziono zamówienia.")
        return row

    def create_from_demands(self, *, demand_ids: list[int], supplier_id: int, company_id: int, branch_id: int | None, actor, order_date: date | None = None, expected_delivery_date: date | None = None, notes: str | None = None) -> PurchaseOrder:
        self._assert_manage(actor)
        if not demand_ids:
            raise PurchaseOrderValidationError("Wybierz co najmniej jedno zapotrzebowanie.")
        supplier = db.session.scalar(select(CatalogSupplier).where(CatalogSupplier.id == supplier_id, CatalogSupplier.company_id == company_id, CatalogSupplier.is_active.is_(True)))
        if supplier is None:
            raise PurchaseOrderValidationError("Nie znaleziono aktywnego dostawcy.")
        query = select(PartDemand).options(selectinload(PartDemand.inventory_item)).where(PartDemand.id.in_(demand_ids), PartDemand.company_id == company_id, PartDemand.is_active.is_(True), PartDemand.status.in_([PartDemandStatusEnum.NEW.value, PartDemandStatusEnum.TO_ORDER.value, PartDemandStatusEnum.IN_PURCHASE.value]))
        if branch_id is not None and not self._is_admin(actor):
            query = query.where(PartDemand.branch_id == branch_id)
        demands = list(db.session.scalars(query).all())
        if len(demands) != len(set(demand_ids)):
            raise PurchaseOrderValidationError("Niektóre zapotrzebowania są niedostępne lub już zamknięte.")
        if any(d.inventory_item is None for d in demands):
            raise PurchaseOrderValidationError("Nie znaleziono części dla wybranych zapotrzebowań.")

        po = PurchaseOrder(po_number=self._next_number(company_id), supplier_id=supplier.id, status=PurchaseOrderStatusEnum.DRAFT.value, order_date=order_date or date.today(), expected_delivery_date=expected_delivery_date, notes=(notes or "").strip() or None, company_id=company_id, branch_id=branch_id, created_by=getattr(actor, "id", None), updated_by=getattr(actor, "id", None))
        db.session.add(po)
        db.session.flush()
        groups: dict[int, list[PartDemand]] = {}
        for demand in demands:
            groups.setdefault(demand.inventory_item_id, []).append(demand)
        for part_id, grouped in groups.items():
            part = grouped[0].inventory_item
            quantity = sum((Decimal(d.missing_quantity) for d in grouped), Decimal("0"))
            if quantity <= 0:
                continue
            price = Decimal(part.purchase_price_net or 0)
            vat = Decimal(part.vat.rate) if part.vat else Decimal("0")
            total_net = (quantity * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total_vat = (total_net * vat / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            item = PurchaseOrderItem(purchase_order_id=po.id, part_id=part.id, code_snapshot=part.code, manufacturer_snapshot=None, quantity_ordered=quantity, unit="szt.", unit_price_net=price, vat_rate=vat, total_net=total_net, total_vat=total_vat, total_gross=total_net + total_vat, expected_delivery_date=expected_delivery_date, created_by=getattr(actor, "id", None), updated_by=getattr(actor, "id", None))
            db.session.add(item)
            db.session.flush()
            for demand in grouped:
                db.session.add(PurchaseOrderDemandLink(purchase_order_item_id=item.id, part_demand_id=demand.id, allocated_quantity=Decimal(demand.missing_quantity), created_by=getattr(actor, "id", None), updated_by=getattr(actor, "id", None)))
                demand.status = PartDemandStatusEnum.IN_PURCHASE.value
            po.total_net += total_net
            po.total_vat += total_vat
            po.total_gross += total_net + total_vat
        self._history(po, "CREATED", None, po.status, "Utworzono zamówienie z zapotrzebowań", actor)
        db.session.commit()
        return po

    def create_order(self, *, items: list[dict], supplier_id: int, company_id: int, branch_id: int | None, actor, order_date: date | None = None, expected_delivery_date: date | None = None, notes: str | None = None) -> PurchaseOrder:
        """Create a draft purchase order from explicitly selected catalog items."""
        self._assert_manage(actor)
        if not items:
            raise PurchaseOrderValidationError("Dodaj co najmniej jedną pozycję do zamówienia.")
        supplier = db.session.scalar(
            select(CatalogSupplier).where(
                CatalogSupplier.id == supplier_id,
                CatalogSupplier.company_id == company_id,
                CatalogSupplier.is_active.is_(True),
            )
        )
        if supplier is None:
            raise PurchaseOrderValidationError("Nie znaleziono aktywnego dostawcy.")

        po = PurchaseOrder(
            po_number=self._next_number(company_id),
            supplier_id=supplier.id,
            status=PurchaseOrderStatusEnum.DRAFT.value,
            order_date=order_date or date.today(),
            expected_delivery_date=expected_delivery_date,
            notes=(notes or "").strip() or None,
            company_id=company_id,
            branch_id=branch_id,
            created_by=getattr(actor, "id", None),
            updated_by=getattr(actor, "id", None),
        )
        db.session.add(po)
        db.session.flush()
        seen: set[int] = set()
        try:
            for payload in items:
                try:
                    part_id = int(payload.get("part_id"))
                except (TypeError, ValueError):
                    raise PurchaseOrderValidationError("Wybierz prawidłowy produkt z katalogu.") from None
                if part_id <= 0 or part_id in seen:
                    raise PurchaseOrderValidationError("Produkt jest nieprawidłowy lub został dodany więcej niż raz.")
                seen.add(part_id)
                part = db.session.scalar(
                    select(CatalogPart)
                    .options(selectinload(CatalogPart.vat))
                    .where(
                        CatalogPart.id == part_id,
                        CatalogPart.company_id == company_id,
                        CatalogPart.is_active.is_(True),
                    )
                )
                if part is None or part.vat is None or not part.vat.is_active:
                    raise PurchaseOrderValidationError("Nie znaleziono aktywnego produktu lub jego stawki VAT.")
                quantity = self._positive_decimal(payload.get("quantity_ordered"), "ilość zamawiana")
                if quantity != quantity.to_integral_value():
                    raise PurchaseOrderValidationError("Ilość zamawiana musi być liczbą całkowitą, tak jak stan magazynowy i ilość PZ.")
                price = self._non_negative_decimal(payload.get("unit_price_net", part.purchase_price_net), "cena zakupu netto")
                vat_rate = Decimal(part.vat.rate)
                total_net = (quantity * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                total_vat = (total_net * vat_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                total_gross = total_net + total_vat
                db.session.add(PurchaseOrderItem(
                    purchase_order_id=po.id,
                    part_id=part.id,
                    code_snapshot=part.code,
                    manufacturer_snapshot=None,
                    quantity_ordered=quantity,
                    quantity_received=Decimal("0"),
                    unit="szt.",
                    unit_price_net=price,
                    vat_rate=vat_rate,
                    total_net=total_net,
                    total_vat=total_vat,
                    total_gross=total_gross,
                    expected_delivery_date=expected_delivery_date,
                    created_by=getattr(actor, "id", None),
                    updated_by=getattr(actor, "id", None),
                ))
                po.total_net += total_net
                po.total_vat += total_vat
                po.total_gross += total_gross
            self._history(po, "CREATED", None, po.status, "Utworzono zamówienie z katalogu", actor)
            db.session.commit()
            return po
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _positive_decimal(value, label: str) -> Decimal:
        try:
            amount = Decimal(str(value))
        except Exception:
            raise PurchaseOrderValidationError(f"Nieprawidłowa wartość pola: {label}.") from None
        if not amount.is_finite() or amount <= 0:
            raise PurchaseOrderValidationError(f"Pole {label} musi być większe od zera.")
        return amount

    @staticmethod
    def _non_negative_decimal(value, label: str) -> Decimal:
        try:
            amount = Decimal(str(value))
        except Exception:
            raise PurchaseOrderValidationError(f"Nieprawidłowa wartość pola: {label}.") from None
        if not amount.is_finite() or amount < 0:
            raise PurchaseOrderValidationError(f"Pole {label} nie może być ujemne.")
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def update_order(self, *, order_id: int, supplier_id: int, order_date: date, expected_delivery_date: date | None, notes: str | None, company_id: int, branch_id: int | None, actor) -> PurchaseOrder:
        self._assert_manage(actor)
        po = self.get_order(order_id=order_id, company_id=company_id, branch_id=branch_id, actor=actor)
        if po.status not in {PurchaseOrderStatusEnum.DRAFT.value, PurchaseOrderStatusEnum.SENT.value}:
            raise PurchaseOrderValidationError("Tego zamówienia nie można już edytować.")
        supplier = db.session.scalar(select(CatalogSupplier).where(CatalogSupplier.id == supplier_id, CatalogSupplier.company_id == company_id, CatalogSupplier.is_active.is_(True)))
        if supplier is None:
            raise PurchaseOrderValidationError("Nie znaleziono aktywnego dostawcy.")
        po.supplier_id = supplier.id
        po.order_date = order_date
        po.expected_delivery_date = expected_delivery_date
        po.notes = (notes or "").strip() or None
        po.updated_by = getattr(actor, "id", None)
        self._history(po, "EDITED", po.status, po.status, "Edytowano zamówienie", actor)
        db.session.commit()
        return po

    def update_status(self, *, order_id: int, status: str, company_id: int, branch_id: int | None, actor) -> PurchaseOrder:
        normalized = str(status or "").upper()
        if normalized not in {value for value, _ in [(item.value, item.name) for item in PurchaseOrderStatusEnum]}:
            raise PurchaseOrderValidationError("Nieprawidłowy status zamówienia.")
        if normalized in {PurchaseOrderStatusEnum.PARTIAL.value, PurchaseOrderStatusEnum.COMPLETED.value}:
            raise PurchaseOrderValidationError("Status realizacji jest wyliczany na podstawie zaksięgowanych dokumentów PZ.")
        po = self.get_order(order_id=order_id, company_id=company_id, branch_id=branch_id, actor=actor)
        if normalized != po.status and normalized not in self._STATUS_TRANSITIONS.get(po.status, set()):
            raise PurchaseOrderValidationError(f"Niedozwolona zmiana statusu: {po.status} -> {normalized}.")
        if normalized in {PurchaseOrderStatusEnum.CONFIRMED.value, PurchaseOrderStatusEnum.CANCELLED.value}:
            self._assert_approve(actor)
        else:
            self._assert_manage(actor)
        old = po.status
        po.status = normalized
        po.updated_by = getattr(actor, "id", None)
        self._history(po, "STATUS_CHANGED", old, normalized, f"Zmieniono status: {old} -> {normalized}", actor)
        db.session.commit()
        return po

    def get_suppliers(self, *, company_id: int) -> list[CatalogSupplier]:
        return list(db.session.scalars(
            select(CatalogSupplier)
            .where(CatalogSupplier.company_id == company_id, CatalogSupplier.is_active.is_(True))
            .order_by(CatalogSupplier.name.asc(), CatalogSupplier.id.asc())
        ).all())

    def get_catalog_suggestion(self, *, part_id: int, company_id: int,
                               branch_id: int | None, actor) -> dict[str, object]:
        """Return a fail-closed, read-only replenishment estimate for a part.

        Validated active reservations plus validated unreserved demand are the
        service-order requirement. Non-cancelled PO line balances are counted
        once per line, not again through demand links or receipt summaries.
        """
        self._assert_manage(actor)
        from app.models.catalog_stock_movement import CatalogStockMovement
        from app.models.goods_receipt import GoodsReceipt, GoodsReceiptStatusEnum
        from app.models.goods_receipt_item import GoodsReceiptItem
        from app.models.inventory_reservation import InventoryReservation
        from app.models.service_order import ServiceOrder
        from app.models.service_order_part_reservation import ServiceOrderPartReservation
        from app.part_demands import consistency
        from app.part_demands.exceptions import PartDemandValidationError

        part_query = select(CatalogPart).where(
            CatalogPart.id == part_id, CatalogPart.company_id == company_id,
            CatalogPart.is_active.is_(True))
        if branch_id is not None and not self._is_admin(actor):
            part_query = part_query.where(or_(CatalogPart.branch_id == branch_id,
                CatalogPart.branch_id.is_(None)))
        part = db.session.scalar(part_query)
        if part is None:
            raise PurchaseOrderNotFoundError("Nie znaleziono produktu w bieżącym zakresie.")

        reasons: list[str] = []
        coverage = consistency.stock_coverage(part, company_id=company_id)
        reservation_ambiguous = bool(coverage["ambiguous"])
        demand_ambiguous = False
        purchase_ambiguous = False
        stock_ambiguous = False
        reservations = list(db.session.scalars(select(ServiceOrderPartReservation).where(
            ServiceOrderPartReservation.part_id == part.id,
            ServiceOrderPartReservation.company_id == company_id,
            ServiceOrderPartReservation.is_active.is_(True),
            ServiceOrderPartReservation.status == "RESERVED")).all())
        legacy_reservations = list(db.session.scalars(select(InventoryReservation).where(
            InventoryReservation.inventory_item_id == part.id,
            InventoryReservation.company_id == company_id,
            InventoryReservation.is_active.is_(True),
            InventoryReservation.status == "RESERVED")).all())
        if coverage["ambiguous"]:
            reasons.append("Rezerwacje historyczne lub ich kopie wymagają uzgodnienia.")
        for hold in reservations:
            hold_quantity = Decimal(hold.quantity)
            if not hold_quantity.is_finite() or hold_quantity < 0:
                reservation_ambiguous = True
                reasons.append("Ilość aktywnej rezerwacji jest nieprawidłowa.")
                break
        active_reservations = [*reservations, *legacy_reservations]
        if active_reservations:
            orders = {row.id: row for row in db.session.scalars(select(ServiceOrder).where(
                ServiceOrder.id.in_({row.service_order_id for row in active_reservations}),
                ServiceOrder.company_id == company_id,
                ServiceOrder.is_active.is_(True))).all()}
            for hold in active_reservations:
                order = orders.get(hold.service_order_id)
                if (order is None or order.branch_id != hold.branch_id
                        or (part.branch_id is not None and order.branch_id not in {None, part.branch_id})):
                    reservation_ambiguous = True
                    reasons.append("Rezerwacja wskazuje niezgodne lub nieaktywne zlecenie.")
                    break
            hold_order_references = list({str(row.service_order_id) for row in active_reservations})
            if hold_order_references:
                old_reservation_movements = db.session.scalar(select(CatalogStockMovement.id).where(
                    CatalogStockMovement.company_id == company_id,
                    CatalogStockMovement.part_id == part.id,
                    CatalogStockMovement.reference_type == "SERVICE_ORDER",
                    CatalogStockMovement.reference_id.in_(hold_order_references),
                    CatalogStockMovement.movement_type == "RESERVATION",
                    CatalogStockMovement.stock_before != CatalogStockMovement.stock_after).limit(1))
                if old_reservation_movements is not None:
                    reservation_ambiguous = True
                    reasons.append("Historyczne ruchy rezerwacji wymagają uzgodnienia.")

        active_demands = list(db.session.scalars(select(PartDemand).where(
            PartDemand.inventory_item_id == part.id, PartDemand.company_id == company_id,
            PartDemand.is_active.is_(True),
            PartDemand.status != PartDemandStatusEnum.CANCELLED.value)).all())
        demand_unreserved = Decimal("0")
        for demand in active_demands:
            try:
                _item, actual_reserved, used = consistency.allocation(demand)
            except PartDemandValidationError as exc:
                demand_ambiguous = True
                reasons.append(str(exc))
                continue
            remaining = consistency.missing(demand.requested_quantity, actual_reserved, used)
            if (Decimal(demand.reserved_quantity) != actual_reserved
                    or Decimal(demand.missing_quantity) != remaining):
                demand_ambiguous = True
                reasons.append("Zapisane ilości zapotrzebowania nie zgadzają się z rezerwacją lub zaksięgowanym RW.")
                continue
            if demand.status == PartDemandStatusEnum.DELIVERED.value and remaining > 0:
                demand_ambiguous = True
                reasons.append("Zaspokojone zapotrzebowanie ma nadal niepokrytą ilość.")
                continue
            demand_unreserved += remaining

        po_rows = db.session.execute(
            select(PurchaseOrder, PurchaseOrderItem).join(
                PurchaseOrderItem, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id
            ).where(
                PurchaseOrder.company_id == company_id,
                PurchaseOrder.is_active.is_(True),
                PurchaseOrderItem.part_id == part.id,
                PurchaseOrderItem.is_active.is_(True),
            )
        ).all()
        po_item_ids = [item.id for _po, item in po_rows]
        posted_receipts: dict[int, Decimal] = {}
        link_rows: dict[int, list[PurchaseOrderDemandLink]] = {}
        if po_item_ids:
            receipt_sums = db.session.execute(
                select(GoodsReceiptItem.purchase_order_item_id,
                    func.sum(GoodsReceiptItem.quantity_received))
                .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptItem.goods_receipt_id)
                .where(GoodsReceiptItem.purchase_order_item_id.in_(po_item_ids),
                    GoodsReceiptItem.is_active.is_(True),
                    GoodsReceipt.company_id == company_id,
                    GoodsReceipt.is_active.is_(True),
                    GoodsReceipt.status == GoodsReceiptStatusEnum.POSTED.value)
                .group_by(GoodsReceiptItem.purchase_order_item_id)
            ).all()
            posted_receipts = {item_id: Decimal(quantity or 0)
                for item_id, quantity in receipt_sums}
            linked_rows = db.session.execute(
                select(PurchaseOrderDemandLink, PartDemand).join(
                    PartDemand, PartDemand.id == PurchaseOrderDemandLink.part_demand_id
                ).where(PurchaseOrderDemandLink.purchase_order_item_id.in_(po_item_ids),
                    PurchaseOrderDemandLink.is_active.is_(True))
            ).all()
            for link, linked_demand in linked_rows:
                link_rows.setdefault(link.purchase_order_item_id, []).append(link)
                if (linked_demand.company_id != company_id
                        or linked_demand.inventory_item_id != part.id):
                    purchase_ambiguous = True
                    reasons.append("Powiązanie pozycji zamówienia z zapotrzebowaniem jest niespójne.")

        pending_purchase = Decimal("0")
        for po, item in po_rows:
            ordered = Decimal(item.quantity_ordered)
            received = Decimal(item.quantity_received)
            posted_received = posted_receipts.get(item.id, Decimal("0"))
            if (not ordered.is_finite() or not received.is_finite()
                    or ordered < 0 or received < 0 or received > ordered
                    or received != posted_received):
                purchase_ambiguous = True
                reasons.append("Ilość przyjęta w zamówieniu nie zgadza się z zaksięgowanymi dokumentami PZ.")
                continue
            links = link_rows.get(item.id, [])
            allocated = Decimal("0")
            linked_received = Decimal("0")
            links_valid = True
            for link in links:
                link_allocated = Decimal(link.allocated_quantity)
                link_received = Decimal(link.received_quantity)
                if (not link_allocated.is_finite() or not link_received.is_finite()
                        or link_allocated < 0 or link_received < 0
                        or link_received > link_allocated):
                    links_valid = False
                    break
                allocated += link_allocated
                linked_received += link_received
            expected_link_received = min(received, allocated)
            if (not links_valid or allocated > ordered or linked_received != expected_link_received):
                purchase_ambiguous = True
                reasons.append("Alokacje zapotrzebowań do zamówienia wymagają uzgodnienia.")
                continue
            if po.status == PurchaseOrderStatusEnum.CANCELLED.value:
                continue
            if po.status not in {status.value for status in PurchaseOrderStatusEnum}:
                purchase_ambiguous = True
                reasons.append("Zamówienie ma nieznany status.")
                continue
            if po.status == PurchaseOrderStatusEnum.COMPLETED.value and received < ordered:
                purchase_ambiguous = True
                reasons.append("Zamówienie oznaczone jako zrealizowane ma nieprzyjętą ilość.")
                continue
            if (part.branch_id is not None and po.branch_id not in {None, part.branch_id}):
                purchase_ambiguous = True
                reasons.append("Zamówienie dostawcy dotyczy niezgodnego oddziału.")
                continue
            pending_purchase += ordered - received

        physical_stock = Decimal(part.current_stock)
        if not physical_stock.is_finite() or physical_stock < 0:
            stock_ambiguous = True
            reasons.append("Fizyczny stan produktu jest nieprawidłowy.")
        reserved_quantity = coverage["total_reserved"]
        reservation_ambiguous = reservation_ambiguous or reserved_quantity is None
        ambiguous = (bool(reasons) or reservation_ambiguous or demand_ambiguous
            or purchase_ambiguous or stock_ambiguous)
        suggested = None if ambiguous else max(
            Decimal("0"), reserved_quantity + demand_unreserved
            - physical_stock - pending_purchase)
        return {
            "part_id": part.id,
            "current_stock": str(physical_stock),
            "reserved_quantity": None if reserved_quantity is None else str(reserved_quantity),
            "unreserved_demand_quantity": str(demand_unreserved),
            "pending_purchase_quantity": str(pending_purchase),
            "suggested_quantity": None if suggested is None else str(suggested),
            "ambiguous": ambiguous,
            "reservation_ambiguous": reservation_ambiguous,
            "demand_ambiguous": demand_ambiguous,
            "purchase_ambiguous": purchase_ambiguous,
            "stock_ambiguous": stock_ambiguous,
            "message": " ".join(dict.fromkeys(reasons)) or None,
        }

    def _next_number(self, company_id: int) -> str:
        year = date.today().year
        prefix = f"PO/{year}/"
        count = db.session.scalar(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.company_id == company_id, PurchaseOrder.po_number.like(f"{prefix}%"))) or 0
        return f"{prefix}{int(count) + 1:06d}"

    def _history(self, po, event_type, old_status, new_status, description, actor):
        po.history.append(PurchaseOrderHistory(event_type=event_type, old_status=old_status, new_status=new_status, description=description, changed_by=getattr(actor, "id", None), created_by=getattr(actor, "id", None), updated_by=getattr(actor, "id", None)))

    def _assert_view(self, actor):
        if not (self._is_admin(actor) or self._is_purchase(actor) or self._is_mechanic(actor) or self._is_manager(actor)):
            raise PurchaseOrderPermissionError("Brak uprawnień do podglądu zamówień.")

    def _assert_manage(self, actor):
        if not (self._is_admin(actor) or self._is_purchase(actor)):
            raise PurchaseOrderPermissionError("Tylko magazynier lub zakupy mogą zarządzać zamówieniami.")

    def _assert_approve(self, actor):
        if not (self._is_admin(actor) or self._is_manager(actor)):
            raise PurchaseOrderPermissionError("Tylko kierownik lub administrator może zatwierdzać i anulować zamówienia.")

    def _names(self, actor):
        return {(role.name or "").strip().lower() for role in getattr(actor, "roles", [])}

    def _is_admin(self, actor): return "administrator" in self._names(actor)
    def _is_manager(self, actor): return "kierownik" in self._names(actor)
    def _is_purchase(self, actor): return bool(self._names(actor) & {"zakupy", "magazyn", "magazynier", "zakupowiec", "warehouse", "purchase"})
    def _is_mechanic(self, actor): return bool(self._names(actor) & {"mechanik", "technik", "technician", "repairman"})


purchase_order_service = PurchaseOrderService()