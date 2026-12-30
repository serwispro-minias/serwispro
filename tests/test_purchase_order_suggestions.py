from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.extensions import db
from app.models.catalog_supplier import CatalogSupplier
from app.models.inventory_reservation import InventoryReservation
from app.models.part_demand import PartDemand
from app.models.purchase_order import PurchaseOrderStatusEnum
from app.models.purchase_order_item import PurchaseOrderItem
from app.models.service_order import ServiceOrder
from app.models.service_order_item import ServiceOrderItem
from app.models.service_order_part_reservation import ServiceOrderPartReservation
from app.models.stock_issue_item import StockIssueItem
from app.part_demands.exceptions import PartDemandValidationError
from app.purchase_orders.exceptions import PurchaseOrderNotFoundError
from app.purchase_orders.service import PurchaseOrderService
from tests.test_order_parts_settlement import _add, _post, _use, app, settlement


def _supplier(data):
    supplier = CatalogSupplier(code="SUG-SUP", name="Suggestion supplier", company_id=data.company_id, is_active=True)
    db.session.add(supplier)
    db.session.commit()
    return supplier


def _suggestion_service(data):
    return PurchaseOrderService(), _supplier(data)


def _add_hold(data, *, order_id=None, quantity="1", copies=1):
    order_id = order_id or data.order_id
    order = db.session.get(ServiceOrder, order_id)
    assert order is not None
    item = ServiceOrderItem(
        service_order_id=order_id, item_type="PART", item_id=data.part_id,
        quantity=Decimal(quantity), reserved_quantity=Decimal(quantity),
        used_quantity=Decimal("0"), returned_quantity=Decimal("0"),
        unit_price_net=Decimal("10"), discount_percent=Decimal("0"),
        vat_rate=Decimal("23"), total_net=Decimal("10"),
        company_id=data.company_id, branch_id=order.branch_id,
    )
    db.session.add(item)
    db.session.flush()
    holds = [ServiceOrderPartReservation(
        service_order_id=order_id, part_id=data.part_id, quantity=Decimal(quantity) / copies,
        status="RESERVED", company_id=data.company_id, branch_id=order.branch_id,
    ) for _ in range(copies)]
    db.session.add_all(holds)
    db.session.commit()
    return item, holds


def _create_po(service, supplier, data, quantity, *, status=None):
    order = service.create_order(
        items=[{"part_id": data.part_id, "quantity_ordered": str(quantity), "unit_price_net": "10"}],
        supplier_id=supplier.id, company_id=data.company_id, branch_id=data.branch_id,
        actor=data.warehouse,
    )
    if status:
        if status == PurchaseOrderStatusEnum.CONFIRMED.value:
            service.update_status(order_id=order.id, status=PurchaseOrderStatusEnum.SENT.value,
                company_id=data.company_id, branch_id=data.branch_id, actor=data.warehouse)
        service.update_status(order_id=order.id, status=status,
            company_id=data.company_id, branch_id=data.branch_id,
            actor=SimpleNamespace(id=data.user_id, roles=[SimpleNamespace(name="Kierownik")]))
    db.session.refresh(order)
    return order, order.items[0]


def _suggest(service, part_id, data):
    return service.get_catalog_suggestion(part_id=part_id, company_id=data.company_id,
        branch_id=data.branch_id, actor=data.warehouse)


def test_suggestion_stock_10_holds_16_no_open_purchase_is_6(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        _add_hold(settlement, quantity="16")
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["current_stock"]) == 10
        assert Decimal(result["reserved_quantity"]) == 16
        assert Decimal(result["pending_purchase_quantity"]) == 0
        assert Decimal(result["suggested_quantity"]) == 6
        assert not result["ambiguous"]


def test_suggestion_subtracts_open_purchase_quantity_once(app, settlement):
    with app.app_context():
        service, supplier = _suggestion_service(settlement)
        _add_hold(settlement, quantity="16")
        _create_po(service, supplier, settlement, "4")
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["pending_purchase_quantity"]) == 4
        assert Decimal(result["suggested_quantity"]) == 2


def test_suggestion_is_zero_when_physical_stock_exceeds_reservations(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        _add_hold(settlement, quantity="8")
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["current_stock"]) == 10
        assert Decimal(result["reserved_quantity"]) == 8
        assert Decimal(result["suggested_quantity"]) == 0


def test_suggestion_stock_zero_and_reservations_five_is_five(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        from app.models.catalog_part import CatalogPart
        part = db.session.get(CatalogPart, settlement.part_id)
        part.current_stock = 0
        db.session.commit()
        _add_hold(settlement, quantity="5")
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["current_stock"]) == 0
        assert Decimal(result["suggested_quantity"]) == 5


def test_partial_posted_receipt_reduces_pending_and_increases_physical_stock(app, settlement):
    from app.goods_receipts.service import GoodsReceiptService
    from app.models.catalog_part import CatalogPart

    with app.app_context():
        service, supplier = _suggestion_service(settlement)
        _add_hold(settlement, quantity="16")
        po, po_item = _create_po(service, supplier, settlement, "4",
            status=PurchaseOrderStatusEnum.CONFIRMED.value)
        receipt_service = GoodsReceiptService()
        receipt = receipt_service.create_receipt(
            purchase_order_id=po.id,
            items=[{"purchase_order_item_id": po_item.id, "quantity_received": "2"}],
            company_id=settlement.company_id, branch_id=settlement.branch_id,
            actor=settlement.warehouse, supplier_id=supplier.id,
        )
        assert receipt.status == "DRAFT"
        before_post = _suggest(service, settlement.part_id, settlement)
        assert Decimal(before_post["current_stock"]) == 10
        assert Decimal(before_post["pending_purchase_quantity"]) == 4
        assert Decimal(before_post["suggested_quantity"]) == 2

        receipt_service.accept_receipt(receipt_id=receipt.id,
            company_id=settlement.company_id, branch_id=settlement.branch_id,
            actor=settlement.warehouse)
        result = _suggest(service, settlement.part_id, settlement)
        part = db.session.get(CatalogPart, settlement.part_id)
        assert part.current_stock == 12
        assert Decimal(po_item.quantity_received) == 2
        assert Decimal(result["pending_purchase_quantity"]) == 2
        assert Decimal(result["suggested_quantity"]) == 2


def test_cancelled_purchase_order_does_not_cover_shortage(app, settlement):
    with app.app_context():
        service, supplier = _suggestion_service(settlement)
        _add_hold(settlement, quantity="16")
        po, _item = _create_po(service, supplier, settlement, "4")
        service.update_status(order_id=po.id, status=PurchaseOrderStatusEnum.CANCELLED.value,
            company_id=settlement.company_id, branch_id=settlement.branch_id,
            actor=SimpleNamespace(id=settlement.user_id, roles=[SimpleNamespace(name="Kierownik")]))
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["pending_purchase_quantity"]) == 0
        assert Decimal(result["suggested_quantity"]) == 6


def test_released_reservations_are_not_counted(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item, holds = _add_hold(settlement, quantity="8")
        item.reserved_quantity = Decimal("0")
        for hold in holds:
            hold.status = "RELEASED"
            hold.is_active = False
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["reserved_quantity"]) == 0
        assert Decimal(result["suggested_quantity"]) == 0


def test_posted_rw_usage_is_not_counted_again_as_uncovered_need(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item = _add(settlement, "5")
        demand = PartDemand(
            service_order_id=settlement.order_id, service_order_item_id=item.id,
            inventory_item_id=settlement.part_id, requested_quantity=Decimal("5"),
            reserved_quantity=Decimal("5"), missing_quantity=Decimal("0"),
            status="TO_ORDER", priority="NORMAL", company_id=settlement.company_id,
            branch_id=settlement.branch_id,
        )
        db.session.add(demand)
        db.session.commit()
        issue = _use(settlement, item, "2")
        _post(settlement, issue)
        db.session.refresh(item)
        db.session.refresh(demand)
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(item.used_quantity) == 2
        assert Decimal(result["reserved_quantity"]) == 0
        assert Decimal(result["unreserved_demand_quantity"]) == 3
        assert Decimal(result["suggested_quantity"]) == 0
        line = db.session.query(StockIssueItem).one()
        assert line.part_demand_id == demand.id


def test_linked_purchase_order_covers_demand_once_without_counting_it_as_reservation(app, settlement):
    from app.models.catalog_part import CatalogPart
    from app.models.purchase_order_demand_link import PurchaseOrderDemandLink

    with app.app_context():
        service, supplier = _suggestion_service(settlement)
        part = db.session.get(CatalogPart, settlement.part_id)
        part.current_stock = 0
        db.session.commit()
        item = _add(settlement, "5")
        demand = db.session.query(PartDemand).one()
        assert demand.service_order_item_id == item.id
        before = _suggest(service, settlement.part_id, settlement)
        assert Decimal(before["reserved_quantity"]) == 0
        assert Decimal(before["unreserved_demand_quantity"]) == 5
        assert Decimal(before["suggested_quantity"]) == 5

        po = service.create_from_demands(
            demand_ids=[demand.id], supplier_id=supplier.id,
            company_id=settlement.company_id, branch_id=settlement.branch_id,
            actor=settlement.warehouse,
        )
        link = db.session.query(PurchaseOrderDemandLink).one()
        result = _suggest(service, settlement.part_id, settlement)
        assert link.part_demand_id == demand.id
        assert Decimal(result["pending_purchase_quantity"]) == 5
        assert Decimal(result["unreserved_demand_quantity"]) == 5
        assert Decimal(result["suggested_quantity"]) == 0


def test_reservations_across_multiple_orders_are_aggregated(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        _add_hold(settlement, quantity="8")
        _add_hold(settlement, order_id=settlement.other_order_id, quantity="8")
        result = _suggest(service, settlement.part_id, settlement)
        assert Decimal(result["reserved_quantity"]) == 16
        assert Decimal(result["suggested_quantity"]) == 6


def test_multiple_hold_rows_for_same_order_return_ambiguous_suggestion(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item, holds = _add_hold(settlement, quantity="8", copies=2)
        result = _suggest(service, settlement.part_id, settlement)
        assert not result["ambiguous"]
        assert Decimal(result["reserved_quantity"]) == 8
        assert Decimal(result["suggested_quantity"]) == 0
        assert len(holds) == 2
        assert Decimal(item.reserved_quantity) == 8


def test_multiple_fragments_with_mismatched_item_total_remain_ambiguous(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item, holds = _add_hold(settlement, quantity="8", copies=2)
        holds[0].quantity = Decimal("3")
        holds[1].quantity = Decimal("4")
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert result["ambiguous"]
        assert result["reservation_ambiguous"]
        assert result["suggested_quantity"] is None
        assert Decimal(item.reserved_quantity) == 8


def test_matching_legacy_reservation_mirror_is_not_counted_twice(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item, _holds = _add_hold(settlement, quantity="8", copies=2)
        db.session.add(InventoryReservation(
            service_order_id=settlement.order_id, inventory_item_id=settlement.part_id,
            quantity=Decimal("8"), status="RESERVED", reserved_by=settlement.user_id,
            company_id=settlement.company_id, branch_id=settlement.branch_id,
        ))
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert not result["ambiguous"]
        assert Decimal(result["reserved_quantity"]) == Decimal(item.reserved_quantity) == 8
        assert Decimal(result["suggested_quantity"]) == 0


def test_distinct_order_items_for_same_product_keep_item_reservation_attribution(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        first_item, _first_holds = _add_hold(settlement, quantity="4")
        second_item, _second_holds = _add_hold(settlement, quantity="3")
        first_demand = PartDemand(
            service_order_id=settlement.order_id, service_order_item_id=first_item.id,
            inventory_item_id=settlement.part_id, requested_quantity=Decimal("4"),
            reserved_quantity=Decimal("4"), missing_quantity=Decimal("0"),
            status="DELIVERED", priority="NORMAL", company_id=settlement.company_id,
            branch_id=settlement.branch_id,
        )
        second_demand = PartDemand(
            service_order_id=settlement.order_id, service_order_item_id=second_item.id,
            inventory_item_id=settlement.part_id, requested_quantity=Decimal("3"),
            reserved_quantity=Decimal("3"), missing_quantity=Decimal("0"),
            status="DELIVERED", priority="NORMAL", company_id=settlement.company_id,
            branch_id=settlement.branch_id,
        )
        db.session.add_all([first_demand, second_demand])
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert not result["ambiguous"]
        assert Decimal(result["reserved_quantity"]) == 7
        assert Decimal(result["unreserved_demand_quantity"]) == 0
        assert Decimal(result["suggested_quantity"]) == 0


def test_reservation_branch_mismatch_is_not_used_for_suggestion(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        item, holds = _add_hold(settlement, quantity="8")
        holds[0].branch_id = settlement.other_branch_id
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert result["ambiguous"]
        assert result["suggested_quantity"] is None
        assert "Rezerwacja" in result["message"]


def test_legacy_reservation_from_another_company_is_never_counted(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        _add_hold(settlement, quantity="8")
        db.session.add(InventoryReservation(
            service_order_id=settlement.order_id, inventory_item_id=settlement.part_id,
            quantity=Decimal("8"), status="RESERVED", reserved_by=settlement.user_id,
            company_id=settlement.other_company_id, branch_id=None,
        ))
        db.session.commit()
        result = _suggest(service, settlement.part_id, settlement)
        assert not result["ambiguous"]
        assert Decimal(result["reserved_quantity"]) == 8
        assert Decimal(result["suggested_quantity"]) == 0


def test_suggestion_respects_company_and_branch_product_scope(app, settlement):
    with app.app_context():
        service, _supplier_row = _suggestion_service(settlement)
        with pytest.raises(PurchaseOrderNotFoundError):
            service.get_catalog_suggestion(part_id=settlement.part_id,
                company_id=settlement.other_company_id, branch_id=None,
                actor=settlement.warehouse)
        with pytest.raises(PurchaseOrderNotFoundError):
            service.get_catalog_suggestion(part_id=settlement.part_id,
                company_id=settlement.company_id, branch_id=settlement.other_branch_id,
                actor=settlement.warehouse)


def test_catalog_form_wires_editable_quantity_suggestion_endpoint(auth_client, monkeypatch):
    from app.purchase_orders import routes

    monkeypatch.setattr(routes.purchase_order_service, "get_suppliers", lambda **kwargs: [])
    response = auth_client.get("/purchase-orders/new/catalog")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-suggestion-url="/purchase-orders/catalog-suggestion"' in html
    assert "Sugerowana ilość" in html
    assert 'data-field="quantity_ordered"' not in html  # Quantity stays editable when a product is added dynamically.
    assert "purchase-order-catalog-form.js" in html


def test_suggestion_endpoint_is_tenant_scoped_and_returns_calculation(auth_client, app, settlement, monkeypatch):
    from app.purchase_orders import routes

    values = {"part_id": settlement.part_id, "current_stock": "10", "reserved_quantity": "16",
        "unreserved_demand_quantity": "0", "pending_purchase_quantity": "4",
        "suggested_quantity": "2", "ambiguous": False, "message": None}
    calls = []
    monkeypatch.setattr(routes.purchase_order_service, "get_catalog_suggestion",
        lambda **kwargs: calls.append(kwargs) or values)
    monkeypatch.setattr(routes, "current_user", SimpleNamespace(
        company_id=settlement.company_id, branch_id=settlement.branch_id,
        id=settlement.user_id, roles=[SimpleNamespace(name="Magazynier")]))
    response = auth_client.get(f"/purchase-orders/catalog-suggestion?part_id={settlement.part_id}")
    assert response.status_code == 200
    assert response.get_json() == values
    assert calls[0]["part_id"] == settlement.part_id
    assert calls[0]["company_id"] == settlement.company_id
    assert calls[0]["branch_id"] == settlement.branch_id
