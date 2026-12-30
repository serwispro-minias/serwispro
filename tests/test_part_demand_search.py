from __future__ import annotations

from decimal import Decimal

from app.extensions import db
from app.models.catalog_part import CatalogPart
from app.models.part_demand import PartDemand
from app.models.service_order import ServiceOrder
from app.models.service_order_item import ServiceOrderItem
from tests.test_order_parts_settlement import _add, _create_order, app, settlement


def test_new_demand_form_from_order_locks_order_id(auth_client, app, settlement):
    response = auth_client.get(f"/part-demands/new?order_id={settlement.order_id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert f'value="{settlement.order_id}"' in html
    assert "data-live-search-url=\"/part-demands/search/orders\"" in html
    assert "readonly" in html
    assert "demand-order-results" in html


def test_new_demand_form_from_specific_item_prefills_all_ids(auth_client, app, settlement):
    with app.app_context():
        item = _add(settlement, "2", reserve=False)
        item_id = item.id
        part_id = item.item_id
    response = auth_client.get(
        f"/part-demands/new?order_id={settlement.order_id}&service_order_item_id={item_id}"
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert f'value="{settlement.order_id}"' in html
    assert f'value="{item_id}"' in html
    assert f'value="{part_id}"' in html
    assert "Zarezerwowane" not in html
    assert 'id="service_order_item_id" name="service_order_item_id" type="hidden"' in html


def test_general_demand_form_uses_searches_not_bulk_selects(auth_client):
    response = auth_client.get("/part-demands/new")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'data-live-search-url="/part-demands/search/orders"' in html
    assert 'data-live-search-url="/part-demands/search/parts"' in html
    assert 'data-options-url="/part-demands/search/order-items"' in html
    assert 'id="demand-item-select"' in html
    assert 'name="service_order_id" type="hidden"' in html
    assert 'name="inventory_item_id" type="hidden"' in html
    assert '<select id="inventory_item_id"' not in html


def test_order_search_finds_number_serial_and_external_reference(auth_client, app, settlement):
    with app.app_context():
        order = db.session.get(ServiceOrder, settlement.order_id)
        order.intake_serial_number = "SN-CONTEXT-778"
        order.external_reference = "EXT-CONTEXT-991"
        db.session.commit()
    for query in ("SET-SO-ONE", "SN-CONTEXT-778", "EXT-CONTEXT-991"):
        response = auth_client.get(f"/part-demands/search/orders?q={query}")
        assert response.status_code == 200
        assert settlement.order_id in [row["id"] for row in response.get_json()["items"]]


def test_part_search_matches_name_code_and_barcode(auth_client, app, settlement):
    with app.app_context():
        part = db.session.get(CatalogPart, settlement.part_id)
        part.barcode = "5909912345678"
        db.session.commit()
    for query in ("SET-PART", "Settlement part", "5909912345678"):
        response = auth_client.get(f"/part-demands/search/parts?q={query.replace(' ', '%20')}")
        assert response.status_code == 200
        assert settlement.part_id in [row["id"] for row in response.get_json()["items"]]


def test_order_item_search_requires_order_and_product_and_only_returns_matching_part(auth_client, app, settlement):
    with app.app_context():
        item = _add(settlement, "2", reserve=False)
        item_id = item.id
        original = db.session.get(CatalogPart, settlement.part_id)
        second = CatalogPart(code="SET-OTHER", name="Different part", category_id=original.category_id,
            vat_id=original.vat_id, current_stock=3,
            purchase_price_net=Decimal("2"), sale_price_net=Decimal("4"), **{
                "company_id": settlement.company_id, "branch_id": settlement.branch_id,
            })
        db.session.add(second)
        db.session.commit()
        _add(settlement, "1", item_id=second.id, reserve=False)
        second_id = second.id

    no_context = auth_client.get("/part-demands/search/order-items?q=SET")
    assert no_context.status_code == 200 and no_context.get_json() == {"items": []}
    response = auth_client.get(f"/part-demands/search/order-items?order_id={settlement.order_id}&product_id={settlement.part_id}&q=SET")
    assert response.status_code == 200
    assert [row["id"] for row in response.get_json()["items"]] == [item_id]
    wrong_product = auth_client.get(f"/part-demands/search/order-items?order_id={settlement.order_id}&product_id={second_id}&q=SET")
    assert wrong_product.status_code == 200
    assert [row["id"] for row in wrong_product.get_json()["items"]] != [item_id]


def test_order_item_options_report_real_reservation_separately_from_free_stock(auth_client, app, settlement):
    with app.app_context():
        item = _add(settlement, "2", reserve=False)
        item_id = item.id
        physical_stock = Decimal(str(db.session.get(CatalogPart, settlement.part_id).current_stock))
    response = auth_client.get(f"/part-demands/search/order-items?order_id={settlement.order_id}")
    assert response.status_code == 200
    option = next(row for row in response.get_json()["items"] if row["id"] == item_id)
    assert Decimal(option["reserved_quantity"]) == Decimal("0")
    assert Decimal(option["current_stock"]) == physical_stock
    assert Decimal(option["available_quantity"]) == physical_stock
    assert "rezerwacja rzeczywista: 0.000" in option["display"]


def test_order_and_part_search_respect_branch_and_company(auth_client, app, settlement):
    with app.app_context():
        other_order = _create_order(settlement.company_id, settlement.other_branch_id, "OTHER-BRANCH")
        other_company_order = _create_order(settlement.other_company_id, None, "OTHER-COMPANY")
        own_part = db.session.get(CatalogPart, settlement.part_id)
        other_branch_part = CatalogPart(code="SET-BRANCH", name="Branch only", category_id=own_part.category_id,
            vat_id=own_part.vat_id, current_stock=1, purchase_price_net=Decimal("1"),
            sale_price_net=Decimal("2"), company_id=settlement.company_id, branch_id=settlement.other_branch_id)
        other_company_part = CatalogPart(code="SET-COMPANY", name="Company only", category_id=own_part.category_id,
            vat_id=own_part.vat_id, current_stock=1, purchase_price_net=Decimal("1"),
            sale_price_net=Decimal("2"), company_id=settlement.other_company_id)
        db.session.add_all([other_branch_part, other_company_part])
        db.session.commit()
        other_order_id, other_company_order_id = other_order.id, other_company_order.id
        other_branch_part_id, other_company_part_id = other_branch_part.id, other_company_part.id
    orders = auth_client.get("/part-demands/search/orders?q=OTHER")
    ids = {row["id"] for row in orders.get_json()["items"]}
    assert other_order_id not in ids and other_company_order_id not in ids
    parts = auth_client.get("/part-demands/search/parts?q=SET-")
    part_ids = {row["id"] for row in parts.get_json()["items"]}
    assert other_branch_part_id not in part_ids and other_company_part_id not in part_ids


def test_fixed_order_context_cannot_be_changed_in_post(auth_client, app, settlement):
    before = None
    with app.app_context():
        before = db.session.query(PartDemand).count()
    response = auth_client.post(f"/part-demands/new?order_id={settlement.order_id}", data={
        "service_order_id": str(settlement.other_order_id),
        "inventory_item_id": str(settlement.part_id),
        "requested_quantity": "2", "reserved_quantity": "0",
        "status": "TO_ORDER", "priority": "NORMAL", "notes": "tamper",
    })
    assert response.status_code == 200
    assert "zablokowana przez kontekst" in response.get_data(as_text=True)
    with app.app_context():
        assert db.session.query(PartDemand).count() == before


def test_position_remains_optional_when_order_has_no_matching_line(auth_client, app, settlement):
    response = auth_client.post("/part-demands/new", data={
        "service_order_id": str(settlement.order_id),
        "inventory_item_id": str(settlement.part_id),
        "requested_quantity": "2", "reserved_quantity": "0",
        "status": "TO_ORDER", "priority": "NORMAL", "notes": "optional line",
    })
    assert response.status_code == 302
    with app.app_context():
        demand = db.session.query(PartDemand).one()
        assert demand.service_order_id == settlement.order_id
        assert demand.inventory_item_id == settlement.part_id
        assert demand.service_order_item_id is None
        demand_id = demand.id

    details_response = auth_client.get(f"/part-demands/{demand_id}")
    assert details_response.status_code == 200
    index_response = auth_client.get("/part-demands/")
    assert index_response.status_code == 200