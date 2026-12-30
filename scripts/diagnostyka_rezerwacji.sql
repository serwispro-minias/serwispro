/*
 SerwisPRO — READ-ONLY diagnostics for demand / reservations / RW / stock / PZ.
 MariaDB only. This file contains SELECT statements and read-only CTEs only.
 It performs no DDL, DML, synchronization, or repair.
 
 BEFORE RUNNING:
 1) Replace company_id = 0 below with the target company's companies.id.
 Do not run with 0 unless it is intentionally the company's ID.
 2) branch_id = NULL means inspect all branches, with NULL/unassigned rows
 kept in their own bucket. A numeric branch_id includes only exact-branch
 rows; it does not pull NULL/unassigned rows into that branch. In the all-
 branches view, inspect the branch_id output to isolate NULL rows.
 3) Product codes, demand IDs, and order numbers are listed in each query's
 filter CTE. Edit those literal lists as needed.
 4) The script has one preflight plus 11 independent diagnostic SELECTs, so
 MariaDB CTE scope does not permit one shared parameter CTE for all queries.
 The identical safe defaults company_id=0 and branch_id=NULL are repeated in
 all 11 diagnostics. When changing parameters, edit all 11 params CTEs alike.
 5) Run the preflight first. The project repository migration head is
 8b3d0e5f2c91. Later migrations rename catalog_parts -> inventory_items,
 catalog_suppliers -> suppliers, and remove old stock_issue_items.part_id
 and goods_receipt_items.part_id. If the production alembic_version or
 required-column checks differ, STOP and adapt the script to that actual
 schema before running the remaining SELECTs. Any preflight BRAK TABELI or
 BRAK KOLUMNY is a hard stop.
 
 IMPORTANT SCHEMA NOTE:
 InventoryReservation was originally created with inventory_item_id FK to
 inventory_parts.id. Migration d6e7f8a9b0c1 copies/maps legacy inventory_parts
 into inventory_items by company + product code, but does not drop
 inventory_parts or rewrite InventoryReservation IDs/FK. Therefore this script
 does NOT join legacy reservation IDs directly to inventory_items IDs. It
 resolves the legacy product through inventory_parts.id, then maps by
 company_id + inventory_parts.part_code = inventory_items.code, and reports
 missing/ambiguous mappings.
 */
/* 0. PREFLIGHT. Run this SELECT first. Any BRAK TABELI/BRAK KOLUMNY means STOP:
 do not run the diagnostic queries until the script has been matched to the
 actual production schema. It does not read alembic_version directly, so a
 missing version table cannot abort the other checks. If its row is OK, then
 separately run: SELECT version_num FROM alembic_version;
 
 Repository head is 8b3d0e5f2c91, but production revision is not assumed. */
WITH required_objects AS (
    SELECT 'TABLE' AS object_type,
        'alembic_version' AS table_name,
        NULL AS column_name
    UNION ALL
    SELECT 'COLUMN',
        'alembic_version',
        'version_num'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'service_order_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'inventory_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'requested_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'reserved_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'missing_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'part_demands',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_orders',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'service_orders',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_orders',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_orders',
        'order_number'
    UNION ALL
    SELECT 'COLUMN',
        'service_orders',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'item_type'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'item_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'quantity'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'reserved_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'used_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'returned_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'deleted_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'version'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_items',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'part_id'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'quantity'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'service_order_part_reservations',
        'deleted_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'inventory_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'quantity'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'reserved_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'released_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'deleted_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_reservations',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_parts',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_parts',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_parts',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_parts',
        'part_code'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_parts',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'code'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'name'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'current_stock'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_items',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'issue_number'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'issue_date'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issues',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'stock_issue_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'inventory_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'material_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'service_order_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'part_demand_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'reservation_id'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'quantity_issued'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'stock_issue_items',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'part_id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'movement_type'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'item_type'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'quantity'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'stock_before'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'stock_after'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'reference_type'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'reference_id'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'operation_at'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'catalog_stock_movements',
        'note'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'part_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'service_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'operation_type'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'quantity'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'stock_before'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'stock_after'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'document_number'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'operation_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'inventory_stock_operations',
        'comment'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'purchase_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'receipt_number'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'receipt_date'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'created_at'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipts',
        'updated_at'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'goods_receipt_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'purchase_order_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'inventory_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'demand_id'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'quantity_ordered'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'quantity_received'
    UNION ALL
    SELECT 'COLUMN',
        'goods_receipt_items',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'company_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'branch_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'po_number'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'status'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_orders',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'purchase_order_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'part_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'quantity_ordered'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'quantity_received'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_items',
        'is_active'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'purchase_order_item_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'part_demand_id'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'allocated_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'received_quantity'
    UNION ALL
    SELECT 'COLUMN',
        'purchase_order_demand_links',
        'is_active'
),
object_status AS (
    SELECT r.object_type,
        r.table_name,
        r.column_name,
        t.table_name AS found_table,
        c.column_name AS found_column,
        c.column_type
    FROM required_objects r
        LEFT JOIN information_schema.tables t ON t.table_schema = DATABASE()
        AND t.table_name = r.table_name
        LEFT JOIN information_schema.columns c ON c.table_schema = DATABASE()
        AND c.table_name = r.table_name
        AND c.column_name = r.column_name
)
SELECT CASE
        WHEN found_table IS NULL THEN 'BRAK TABELI'
        WHEN object_type = 'COLUMN'
        AND found_column IS NULL THEN 'BRAK KOLUMNY'
        ELSE 'OK'
    END AS check_status,
    CASE
        WHEN column_name IS NULL THEN table_name
        ELSE CONCAT(table_name, '.', column_name)
    END AS checked_object,
    column_type AS actual_column_type
FROM object_status
ORDER BY checked_object;
/* 1. DEMAND ROWS + SAFE ITEM LINK VALIDATION.
 Replace company_id and the target IDs/codes here. Product discovery uses
 demand.inventory_item_id (not a same-number ID from another table). */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.branch_id,
        i.code,
        i.name,
        i.current_stock,
        i.is_active
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.branch_id,
        so.order_number,
        so.is_active
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
),
target_demands AS (
    SELECT d.*,
        so.branch_id AS service_order_branch_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
        JOIN target_products p ON p.id = d.inventory_item_id
        AND p.company_id = d.company_id
        LEFT JOIN service_orders so ON so.id = d.service_order_id
        AND so.company_id = d.company_id
    WHERE (
            d.id IN (
                SELECT id
                FROM wanted_demand_ids
            )
            OR d.service_order_id IN (
                SELECT id
                FROM target_orders
            )
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
)
SELECT d.id AS demand_id,
    d.company_id AS demand_company_id,
    d.branch_id AS demand_branch_id,
    d.service_order_id,
    so.order_number,
    d.inventory_item_id,
    p.code AS product_code,
    p.name AS product_name,
    p.current_stock,
    d.service_order_item_id,
    soi.item_type AS linked_item_type,
    soi.item_id AS linked_item_product_id,
    soi.company_id AS linked_item_company_id,
    soi.branch_id AS linked_item_branch_id,
    soi.service_order_id AS linked_item_order_id,
    soi.quantity AS linked_item_quantity,
    soi.reserved_quantity AS linked_item_reserved_quantity,
    soi.used_quantity AS linked_item_used_quantity,
    soi.returned_quantity AS linked_item_returned_quantity,
    soi.is_active AS linked_item_is_active,
    CASE
        WHEN d.service_order_item_id IS NULL THEN 'NO_ITEM_LINK'
        WHEN soi.id IS NULL THEN 'ITEM_ID_NOT_FOUND'
        WHEN soi.company_id <> d.company_id THEN 'COMPANY_MISMATCH'
        WHEN NOT (soi.branch_id <=> d.branch_id) THEN 'BRANCH_MISMATCH'
        WHEN soi.service_order_id <> d.service_order_id THEN 'ORDER_MISMATCH'
        WHEN soi.item_type <> 'PART' THEN 'NOT_PART'
        WHEN soi.item_id <> d.inventory_item_id THEN 'PRODUCT_MISMATCH'
        WHEN soi.is_active <> 1 THEN 'ITEM_INACTIVE'
        ELSE 'LINK_OK'
    END AS item_link_check,
    d.requested_quantity,
    d.reserved_quantity AS demand_saved_reserved,
    d.missing_quantity AS demand_saved_missing,
    d.status AS demand_status,
    d.is_active AS demand_is_active,
    d.created_at AS demand_created_at,
    d.updated_at AS demand_updated_at
FROM target_demands d
    LEFT JOIN service_orders so ON so.id = d.service_order_id
    AND so.company_id = d.company_id
    LEFT JOIN inventory_items p ON p.id = d.inventory_item_id
    AND p.company_id = d.company_id
    LEFT JOIN service_order_items soi ON soi.id = d.service_order_item_id
ORDER BY p.code,
    so.order_number,
    d.id;
/* 2. RESERVATION SOURCE TOTALS PER COMPANY / BRANCH / ORDER / PRODUCT.
 Canonical holds and ServiceOrderItem balances are grouped independently.
 Legacy rows map inventory_reservations.inventory_item_id -> inventory_parts.id,
 then inventory_parts.part_code -> inventory_items.code within company. Never
 match those IDs directly and never sum legacy+canonical mirror totals. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.branch_id,
        i.code,
        i.name,
        i.current_stock
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.branch_id,
        so.order_number
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
),
target_demands AS (
    SELECT d.*,
        so.branch_id AS service_order_branch_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
        JOIN target_products p ON p.id = d.inventory_item_id
        AND p.company_id = d.company_id
        LEFT JOIN service_orders so ON so.id = d.service_order_id
        AND so.company_id = d.company_id
    WHERE (
            d.id IN (
                SELECT id
                FROM wanted_demand_ids
            )
            OR d.service_order_id IN (
                SELECT id
                FROM target_orders
            )
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
order_product_scope AS (
    SELECT DISTINCT d.company_id,
        d.branch_id,
        d.service_order_id,
        d.inventory_item_id,
        tp.code
    FROM target_demands d
        JOIN target_products tp ON tp.id = d.inventory_item_id
        AND tp.company_id = d.company_id
    UNION
    SELECT DISTINCT r.company_id,
        r.branch_id,
        so.id,
        r.part_id,
        tp.code
    FROM service_order_part_reservations r
        JOIN service_orders so ON so.id = r.service_order_id
        AND so.company_id = r.company_id
        JOIN target_products tp ON tp.id = r.part_id
        AND tp.company_id = r.company_id
        JOIN params x ON x.company_id = r.company_id
    WHERE (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
    UNION
    SELECT DISTINCT oi.company_id,
        oi.branch_id,
        so.id,
        oi.item_id,
        tp.code
    FROM service_order_items oi
        JOIN service_orders so ON so.id = oi.service_order_id
        AND so.company_id = oi.company_id
        JOIN target_products tp ON tp.id = oi.item_id
        AND tp.company_id = oi.company_id
        JOIN params x ON x.company_id = oi.company_id
    WHERE oi.item_type = 'PART'
        AND (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
    UNION
    SELECT DISTINCT ir.company_id,
        ir.branch_id,
        so.id,
        tp.id,
        tp.code
    FROM inventory_reservations ir
        JOIN inventory_parts ip ON ip.id = ir.inventory_item_id
        AND ip.company_id = ir.company_id
        JOIN inventory_items tp ON tp.company_id = ir.company_id
        AND tp.code = ip.part_code
        JOIN service_orders so ON so.id = ir.service_order_id
        AND so.company_id = ir.company_id
        JOIN params x ON x.company_id = ir.company_id
    WHERE (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
),
canonical_totals AS (
    SELECT r.company_id,
        r.branch_id,
        so.branch_id AS order_branch_id,
        r.service_order_id,
        so.branch_id AS service_order_branch_id,
        r.part_id AS inventory_item_id,
        SUM(
            CASE
                WHEN r.is_active = 1
                AND r.status = 'RESERVED'
                AND r.branch_id <=> so.branch_id THEN r.quantity
                ELSE 0
            END
        ) AS active_reserved,
        SUM(
            CASE
                WHEN r.is_active = 1
                AND r.status = 'RESERVED'
                AND r.branch_id <=> so.branch_id THEN 1
                ELSE 0
            END
        ) AS active_rows,
        SUM(
            CASE
                WHEN r.is_active = 1
                AND r.status = 'RESERVED'
                AND NOT (r.branch_id <=> so.branch_id) THEN r.quantity
                ELSE 0
            END
        ) AS branch_mismatch_reserved,
        SUM(
            CASE
                WHEN r.is_active = 0
                OR r.status <> 'RESERVED' THEN r.quantity
                ELSE 0
            END
        ) AS inactive_or_released_quantity,
        SUM(
            CASE
                WHEN r.is_active = 1
                AND r.status = 'RESERVED'
                AND NOT (r.branch_id <=> so.branch_id) THEN 1
                ELSE 0
            END
        ) AS branch_mismatch_rows
    FROM service_order_part_reservations r
        JOIN service_orders so ON so.id = r.service_order_id
        AND so.company_id = r.company_id
        JOIN target_products tp ON tp.id = r.part_id
        AND tp.company_id = r.company_id
        JOIN params x ON x.company_id = r.company_id
    WHERE (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
    GROUP BY r.company_id,
        r.branch_id,
        so.branch_id,
        r.service_order_id,
        r.part_id
),
legacy_candidates AS (
    SELECT ir.id AS reservation_id,
        ir.company_id,
        ir.branch_id,
        ir.service_order_id,
        ir.quantity,
        ir.status,
        ir.is_active,
        ip.part_code,
        (
            SELECT COUNT(*)
            FROM inventory_items ii
            WHERE ii.company_id = ir.company_id
                AND ii.code = ip.part_code
        ) AS current_product_matches,
        CASE
            WHEN (
                SELECT COUNT(*)
                FROM inventory_items ii
                WHERE ii.company_id = ir.company_id
                    AND ii.code = ip.part_code
            ) = 1 THEN (
                SELECT MAX(ii.id)
                FROM inventory_items ii
                WHERE ii.company_id = ir.company_id
                    AND ii.code = ip.part_code
            )
            ELSE NULL
        END AS mapped_inventory_item_id
    FROM inventory_reservations ir
        JOIN inventory_parts ip ON ip.id = ir.inventory_item_id
        AND ip.company_id = ir.company_id
        JOIN service_orders so ON so.id = ir.service_order_id
        AND so.company_id = ir.company_id
        JOIN params x ON x.company_id = ir.company_id
    WHERE (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
        AND (
            ir.service_order_id IN (
                SELECT id
                FROM target_orders
            )
            OR ip.part_code IN (
                SELECT code
                FROM target_products
            )
        )
),
legacy_mapping_issues AS (
    SELECT lc.company_id,
        lc.branch_id,
        lc.service_order_id,
        tp.id AS inventory_item_id,
        COUNT(*) AS issue_rows
    FROM legacy_candidates lc
        JOIN target_products tp ON tp.company_id = lc.company_id
        AND tp.code = lc.part_code
    WHERE lc.is_active = 1
        AND lc.status = 'RESERVED'
        AND lc.current_product_matches <> 1
    GROUP BY lc.company_id,
        lc.branch_id,
        lc.service_order_id,
        tp.id
),
legacy_totals AS (
    SELECT lc.company_id,
        lc.branch_id,
        so.branch_id AS order_branch_id,
        lc.service_order_id,
        lc.mapped_inventory_item_id AS inventory_item_id,
        SUM(
            CASE
                WHEN lc.is_active = 1
                AND lc.status = 'RESERVED'
                AND lc.branch_id <=> so.branch_id THEN lc.quantity
                ELSE 0
            END
        ) AS active_reserved,
        SUM(
            CASE
                WHEN lc.is_active = 1
                AND lc.status = 'RESERVED'
                AND lc.branch_id <=> so.branch_id THEN 1
                ELSE 0
            END
        ) AS active_rows,
        SUM(
            CASE
                WHEN lc.is_active = 1
                AND lc.status = 'RESERVED'
                AND NOT (lc.branch_id <=> so.branch_id) THEN lc.quantity
                ELSE 0
            END
        ) AS branch_mismatch_reserved,
        SUM(
            CASE
                WHEN lc.is_active = 0
                OR lc.status <> 'RESERVED' THEN lc.quantity
                ELSE 0
            END
        ) AS inactive_or_released_quantity,
        SUM(
            CASE
                WHEN lc.is_active = 1
                AND lc.status = 'RESERVED'
                AND NOT (lc.branch_id <=> so.branch_id) THEN 1
                ELSE 0
            END
        ) AS branch_mismatch_rows
    FROM legacy_candidates lc
        JOIN service_orders so ON so.id = lc.service_order_id
        AND so.company_id = lc.company_id
    WHERE lc.current_product_matches = 1
    GROUP BY lc.company_id,
        lc.branch_id,
        so.branch_id,
        lc.service_order_id,
        lc.mapped_inventory_item_id
),
item_totals AS (
    SELECT oi.company_id,
        oi.branch_id,
        so.branch_id AS order_branch_id,
        oi.service_order_id,
        oi.item_id AS inventory_item_id,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND oi.branch_id <=> so.branch_id THEN oi.reserved_quantity
                ELSE 0
            END
        ) AS active_item_reserved,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND oi.branch_id <=> so.branch_id THEN 1
                ELSE 0
            END
        ) AS active_part_items,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND NOT (oi.branch_id <=> so.branch_id) THEN oi.reserved_quantity
                ELSE 0
            END
        ) AS branch_mismatch_reserved,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND NOT (oi.branch_id <=> so.branch_id) THEN 1
                ELSE 0
            END
        ) AS branch_mismatch_rows,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND oi.branch_id <=> so.branch_id THEN oi.used_quantity
                ELSE 0
            END
        ) AS item_used,
        SUM(
            CASE
                WHEN oi.is_active = 1
                AND oi.branch_id <=> so.branch_id THEN oi.returned_quantity
                ELSE 0
            END
        ) AS item_returned
    FROM service_order_items oi
        JOIN service_orders so ON so.id = oi.service_order_id
        AND so.company_id = oi.company_id
        JOIN target_products tp ON tp.id = oi.item_id
        AND tp.company_id = oi.company_id
        JOIN params x ON x.company_id = oi.company_id
    WHERE oi.item_type = 'PART'
        AND (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
    GROUP BY oi.company_id,
        oi.branch_id,
        so.branch_id,
        oi.service_order_id,
        oi.item_id
)
SELECT s.company_id,
    s.branch_id,
    s.service_order_id,
    so.order_number,
    so.branch_id AS service_order_branch_id,
    s.inventory_item_id,
    s.product_code,
    COALESCE(c.active_reserved, 0) AS canonical_active_reserved,
    COALESCE(c.active_rows, 0) AS canonical_active_rows,
    COALESCE(c.branch_mismatch_reserved, 0) AS canonical_branch_mismatch_reserved,
    COALESCE(c.branch_mismatch_rows, 0) AS canonical_branch_mismatch_rows,
    COALESCE(c.inactive_or_released_quantity, 0) AS canonical_inactive_or_released_quantity,
    COALESCE(l.active_reserved, 0) AS legacy_mapped_active_reserved,
    COALESCE(l.active_rows, 0) AS legacy_active_rows,
    COALESCE(l.branch_mismatch_reserved, 0) AS legacy_branch_mismatch_reserved,
    COALESCE(l.branch_mismatch_rows, 0) AS legacy_branch_mismatch_rows,
    COALESCE(l.inactive_or_released_quantity, 0) AS legacy_inactive_or_released_quantity,
    COALESCE(i.active_item_reserved, 0) AS active_service_order_item_reserved,
    COALESCE(i.active_part_items, 0) AS active_part_item_count,
    COALESCE(i.branch_mismatch_reserved, 0) AS service_order_item_branch_mismatch_reserved,
    COALESCE(i.branch_mismatch_rows, 0) AS service_order_item_branch_mismatch_rows,
    SUM(COALESCE(c.active_reserved, 0)) OVER (
        PARTITION BY s.company_id,
        s.branch_id,
        s.inventory_item_id
    ) AS branch_product_canonical_reserved,
    SUM(COALESCE(l.active_reserved, 0)) OVER (
        PARTITION BY s.company_id,
        s.branch_id,
        s.inventory_item_id
    ) AS branch_product_legacy_reserved,
    SUM(COALESCE(i.active_item_reserved, 0)) OVER (
        PARTITION BY s.company_id,
        s.branch_id,
        s.inventory_item_id
    ) AS branch_product_item_reserved,
    COALESCE(i.item_used, 0) AS service_order_item_used,
    COALESCE(i.item_returned, 0) AS service_order_item_returned,
    COALESCE(lmi.issue_rows, 0) AS ambiguous_legacy_product_mappings,
    CASE
        WHEN NOT (s.branch_id <=> so.branch_id) THEN 'SOURCE_BRANCH_DIFFERS_FROM_ORDER'
        WHEN COALESCE(c.branch_mismatch_rows, 0) > 0
        OR COALESCE(l.branch_mismatch_rows, 0) > 0
        OR COALESCE(i.branch_mismatch_rows, 0) > 0 THEN 'BRANCH_MISMATCH'
        WHEN c.active_rows > 0
        AND l.active_rows > 0
        AND c.active_reserved <> l.active_reserved THEN 'MIRROR_TOTAL_MISMATCH'
        WHEN c.active_rows > 0
        AND i.active_part_items > 0
        AND c.active_reserved <> i.active_item_reserved THEN 'CANONICAL_VS_ITEM_MISMATCH'
        WHEN c.active_rows = 0
        AND l.active_rows > 0
        AND i.active_part_items > 0
        AND l.active_reserved <> i.active_item_reserved THEN 'LEGACY_VS_ITEM_MISMATCH'
        WHEN COALESCE(lmi.issue_rows, 0) > 0 THEN 'LEGACY_PRODUCT_MAPPING_AMBIGUOUS'
        ELSE 'REVIEW_SOURCE_ROWS'
    END AS reconciliation_hint
FROM order_product_scope s
    JOIN service_orders so ON so.id = s.service_order_id
    AND so.company_id = s.company_id
    LEFT JOIN canonical_totals c ON c.company_id = s.company_id
    AND c.branch_id <=> s.branch_id
    AND c.order_branch_id <=> so.branch_id
    AND c.service_order_id = s.service_order_id
    AND c.inventory_item_id = s.inventory_item_id
    LEFT JOIN legacy_totals l ON l.company_id = s.company_id
    AND l.branch_id <=> s.branch_id
    AND l.order_branch_id <=> so.branch_id
    AND l.service_order_id = s.service_order_id
    AND l.inventory_item_id = s.inventory_item_id
    LEFT JOIN item_totals i ON i.company_id = s.company_id
    AND i.branch_id <=> s.branch_id
    AND i.order_branch_id <=> so.branch_id
    AND i.service_order_id = s.service_order_id
    AND i.inventory_item_id = s.inventory_item_id
    LEFT JOIN legacy_mapping_issues lmi ON lmi.company_id = s.company_id
    AND lmi.branch_id <=> s.branch_id
    AND lmi.service_order_id = s.service_order_id
    AND lmi.inventory_item_id = s.inventory_item_id
ORDER BY s.product_code,
    s.branch_id,
    so.order_number;
/* 3. DETAIL ROWS FOR BOTH RESERVATION TABLES.
 This is the source-of-truth inspection. Legacy product IDs are displayed
 alongside inventory_parts.part_code and the number of current inventory_items
 matching company+code. Only a unique code mapping can be compared safely. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.order_number
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
)
SELECT 'ServiceOrderPartReservation' AS source_table,
    r.id AS reservation_id,
    r.company_id,
    r.branch_id,
    r.service_order_id,
    so.order_number,
    r.part_id AS source_product_id,
    p.code AS product_code,
    r.quantity,
    r.status,
    r.is_active,
    r.created_at,
    r.updated_at,
    r.deleted_at,
    NULL AS reserved_at,
    NULL AS released_at,
    NULL AS legacy_part_code,
    NULL AS current_product_matches,
    NULL AS mapped_inventory_item_id
FROM service_order_part_reservations r
    JOIN service_orders so ON so.id = r.service_order_id
    AND so.company_id = r.company_id
    JOIN inventory_items p ON p.id = r.part_id
    AND p.company_id = r.company_id
    JOIN target_products tp ON tp.id = p.id
    AND tp.company_id = p.company_id
    JOIN params x ON x.company_id = r.company_id
WHERE (
        x.branch_id IS NULL
        OR r.branch_id = x.branch_id
    )
UNION ALL
SELECT 'InventoryReservation (legacy)' AS source_table,
    ir.id AS reservation_id,
    ir.company_id,
    ir.branch_id,
    ir.service_order_id,
    so.order_number,
    ir.inventory_item_id AS source_product_id,
    COALESCE(ii.code, ip.part_code) AS product_code,
    ir.quantity,
    ir.status,
    ir.is_active,
    ir.created_at,
    ir.updated_at,
    ir.deleted_at,
    ir.reserved_at,
    ir.released_at,
    ip.part_code AS legacy_part_code,
    (
        SELECT COUNT(*)
        FROM inventory_items map_i
        WHERE map_i.company_id = ir.company_id
            AND map_i.code = ip.part_code
    ) AS current_product_matches,
    CASE
        WHEN (
            SELECT COUNT(*)
            FROM inventory_items map_i
            WHERE map_i.company_id = ir.company_id
                AND map_i.code = ip.part_code
        ) = 1 THEN (
            SELECT MAX(map_i.id)
            FROM inventory_items map_i
            WHERE map_i.company_id = ir.company_id
                AND map_i.code = ip.part_code
        )
        ELSE NULL
    END AS mapped_inventory_item_id
FROM inventory_reservations ir
    JOIN service_orders so ON so.id = ir.service_order_id
    AND so.company_id = ir.company_id
    JOIN inventory_parts ip ON ip.id = ir.inventory_item_id
    AND ip.company_id = ir.company_id
    LEFT JOIN inventory_items ii ON ii.company_id = ir.company_id
    AND ii.code = ip.part_code
    AND (
        SELECT COUNT(*)
        FROM inventory_items map_i
        WHERE map_i.company_id = ir.company_id
            AND map_i.code = ip.part_code
    ) = 1
    JOIN params x ON x.company_id = ir.company_id
WHERE (
        EXISTS (
            SELECT 1
            FROM target_products tp
            WHERE tp.company_id = ir.company_id
                AND (
                    tp.code = ip.part_code
                    OR tp.id = ii.id
                )
        )
        OR so.id IN (
            SELECT id
            FROM target_orders
        )
    )
    AND (
        x.branch_id IS NULL
        OR ir.branch_id = x.branch_id
    )
ORDER BY product_code,
    branch_id,
    order_number,
    source_table,
    reservation_id;
/* 4. SERVICE-ORDER ITEMS (include inactive and unexpected item_type rows).
 Compare the sum of active PART.reserved_quantity to canonical/legacy hold
 totals from result 2; never use item_id alone without tenant and type scope. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.order_number
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
)
SELECT oi.id AS service_order_item_id,
    oi.company_id,
    oi.branch_id,
    oi.service_order_id,
    so.order_number,
    oi.item_type,
    oi.item_id AS source_product_id,
    p.code AS product_code,
    oi.quantity,
    oi.reserved_quantity,
    oi.used_quantity,
    oi.returned_quantity,
    oi.is_active,
    oi.version,
    oi.created_at,
    oi.updated_at,
    oi.deleted_at
FROM service_order_items oi
    JOIN service_orders so ON so.id = oi.service_order_id
    AND so.company_id = oi.company_id
    JOIN inventory_items p ON p.id = oi.item_id
    AND p.company_id = oi.company_id
    JOIN target_products tp ON tp.id = p.id
    AND tp.company_id = p.company_id
    JOIN params x ON x.company_id = oi.company_id
WHERE (
        oi.service_order_id IN (
            SELECT id
            FROM target_orders
        )
        OR oi.id IN (
            SELECT service_order_item_id
            FROM part_demands
            WHERE company_id = x.company_id
                AND id IN (
                    SELECT id
                    FROM wanted_demand_ids
                )
        )
    )
    AND (
        x.branch_id IS NULL
        OR oi.branch_id = x.branch_id
    )
ORDER BY p.code,
    so.order_number,
    oi.id;
/* 5a. STOCK ISSUE HEADER + LINE DETAILS. Final schema from migrations includes
 inventory_item_id/material_id/service_order_item_id/part_demand_id/reservation_id.
 Only POSTED rows count as consumption; DRAFT/CANCELLED rows are shown for
 diagnosis but must not be added to RW usage. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.order_number
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
)
SELECT si.id AS stock_issue_id,
    si.company_id,
    si.branch_id AS issue_branch_id,
    si.service_order_id,
    so.order_number,
    si.issue_number,
    si.issue_date,
    si.status AS issue_status,
    si.is_active AS issue_is_active,
    si.created_at AS issue_created_at,
    si.updated_at AS issue_updated_at,
    sii.id AS stock_issue_item_id,
    sii.inventory_item_id,
    p.code AS product_code,
    sii.quantity_issued,
    sii.service_order_item_id,
    sii.part_demand_id,
    sii.reservation_id,
    sii.is_active AS line_is_active,
    sii.created_at AS line_created_at,
    CASE
        WHEN si.status = 'POSTED'
        AND si.is_active = 1
        AND sii.is_active = 1 THEN sii.quantity_issued
        ELSE 0
    END AS quantity_counted_as_posted_rw
FROM stock_issues si
    JOIN stock_issue_items sii ON sii.stock_issue_id = si.id
    JOIN service_orders so ON so.id = si.service_order_id
    AND so.company_id = si.company_id
    JOIN inventory_items p ON p.id = sii.inventory_item_id
    AND p.company_id = si.company_id
    JOIN target_products tp ON tp.id = p.id
    AND tp.company_id = p.company_id
    JOIN target_orders tor ON tor.id = si.service_order_id
    AND tor.company_id = si.company_id
    JOIN params x ON x.company_id = si.company_id
WHERE (
        x.branch_id IS NULL
        OR si.branch_id = x.branch_id
    )
ORDER BY p.code,
    so.order_number,
    si.issue_date,
    si.issue_number,
    sii.id;
/* 5b. Catalog stock ledger for target products across the company. RESERVATION
 and RELEASE rows are informational and do not themselves define current
 holds; ISSUE rows show physical issues, RECEIPT rows show PZ. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
seed_demands AS (
    SELECT d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
)
SELECT m.id AS movement_id,
    m.company_id,
    m.branch_id,
    m.part_id AS inventory_item_id,
    p.code AS product_code,
    m.service_order_id,
    so.order_number,
    m.movement_type,
    m.quantity,
    m.stock_before,
    m.stock_after,
    m.reference_type,
    m.reference_id,
    m.operation_at,
    m.is_active,
    m.created_at,
    m.note
FROM catalog_stock_movements m
    JOIN target_products p ON p.id = m.part_id
    AND p.company_id = m.company_id
    LEFT JOIN service_orders so ON so.id = m.service_order_id
    AND so.company_id = m.company_id
    JOIN params x ON x.company_id = m.company_id
WHERE m.item_type = 'PART'
    AND m.movement_type IN ('RESERVATION', 'RELEASE', 'ISSUE', 'RECEIPT')
    AND (
        x.branch_id IS NULL
        OR m.branch_id = x.branch_id
    )
ORDER BY p.code,
    m.branch_id,
    so.order_number,
    m.operation_at,
    m.id;
/* 5c. Legacy inventory_stock_operations (older ledger). This table uses
 inventory_parts.id in its part_id lineage; resolve product by old code and
 company rather than equating its numeric ID with inventory_items.id. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
seed_demands AS (
    SELECT d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
)
SELECT op.id AS operation_id,
    op.company_id,
    op.branch_id,
    op.service_order_id,
    so.order_number,
    op.part_id AS legacy_inventory_parts_id,
    oldp.part_code AS legacy_product_code,
    (
        SELECT COUNT(*)
        FROM inventory_items current_i
        WHERE current_i.company_id = op.company_id
            AND current_i.code = oldp.part_code
    ) AS current_product_matches,
    op.operation_type,
    op.quantity,
    op.stock_before,
    op.stock_after,
    op.document_number,
    op.operation_at,
    op.is_active,
    op.created_at,
    op.comment
FROM inventory_stock_operations op
    JOIN inventory_parts oldp ON oldp.id = op.part_id
    AND oldp.company_id = op.company_id
    JOIN target_products tp ON tp.company_id = op.company_id
    AND tp.code = oldp.part_code
    LEFT JOIN service_orders so ON so.id = op.service_order_id
    AND so.company_id = op.company_id
    JOIN params x ON x.company_id = op.company_id
WHERE op.operation_type IN (
        'RESERVATION',
        'RESERVATION_RELEASE',
        'ISSUE',
        'SERVICE_USAGE',
        'RETURN',
        'RECEIPT',
        'CONSUMPTION',
        'AUTO_PURCHASE_REQUEST'
    )
    AND (
        x.branch_id IS NULL
        OR op.branch_id = x.branch_id
    )
ORDER BY oldp.part_code,
    op.branch_id,
    so.order_number,
    op.operation_at,
    op.id;
/* 6a. Purchase-order lines and PZ totals, with 1:many sources pre-aggregated
 separately so joining receipts and demand links cannot multiply quantities. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
seed_demands AS (
    SELECT d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
receipt_totals AS (
    SELECT gri.purchase_order_item_id,
        SUM(
            CASE
                WHEN gr.status = 'POSTED'
                AND gr.is_active = 1
                AND gri.is_active = 1 THEN gri.quantity_received
                ELSE 0
            END
        ) AS posted_received,
        SUM(
            CASE
                WHEN gr.status = 'DRAFT'
                AND gr.is_active = 1
                AND gri.is_active = 1 THEN gri.quantity_received
                ELSE 0
            END
        ) AS draft_receipt_quantity,
        SUM(
            CASE
                WHEN gr.status = 'CANCELLED'
                OR gr.is_active = 0
                OR gri.is_active = 0 THEN gri.quantity_received
                ELSE 0
            END
        ) AS cancelled_or_inactive_receipt_quantity
    FROM goods_receipt_items gri
        JOIN goods_receipts gr ON gr.id = gri.goods_receipt_id
        JOIN purchase_order_items receipt_poi ON receipt_poi.id = gri.purchase_order_item_id
        JOIN purchase_orders receipt_po ON receipt_po.id = receipt_poi.purchase_order_id
        AND receipt_po.company_id = gr.company_id
        JOIN target_products receipt_tp ON receipt_tp.id = receipt_poi.part_id
        AND receipt_tp.company_id = receipt_po.company_id
        JOIN params x ON x.company_id = gr.company_id
    WHERE receipt_po.is_active = 1
        AND receipt_poi.is_active = 1
        AND (
            x.branch_id IS NULL
            OR receipt_po.branch_id = x.branch_id
        )
    GROUP BY gri.purchase_order_item_id
),
link_totals AS (
    SELECT l.purchase_order_item_id,
        SUM(
            CASE
                WHEN l.is_active = 1 THEN l.allocated_quantity
                ELSE 0
            END
        ) AS active_link_allocated,
        SUM(
            CASE
                WHEN l.is_active = 1 THEN l.received_quantity
                ELSE 0
            END
        ) AS active_link_received,
        COUNT(
            CASE
                WHEN l.is_active = 1 THEN 1
            END
        ) AS active_link_count
    FROM purchase_order_demand_links l
        JOIN purchase_order_items link_poi ON link_poi.id = l.purchase_order_item_id
        JOIN purchase_orders link_po ON link_po.id = link_poi.purchase_order_id
        JOIN target_products link_tp ON link_tp.id = link_poi.part_id
        AND link_tp.company_id = link_po.company_id
        JOIN params x ON x.company_id = link_po.company_id
    WHERE link_po.is_active = 1
        AND link_poi.is_active = 1
        AND (
            x.branch_id IS NULL
            OR link_po.branch_id = x.branch_id
        )
    GROUP BY l.purchase_order_item_id
)
SELECT po.id AS purchase_order_id,
    po.po_number,
    po.company_id,
    po.branch_id,
    po.status AS purchase_order_status,
    po.is_active AS purchase_order_is_active,
    poi.id AS purchase_order_item_id,
    poi.is_active AS purchase_order_item_active,
    poi.part_id AS inventory_item_id,
    p.code AS product_code,
    poi.quantity_ordered,
    poi.quantity_received AS po_saved_received,
    COALESCE(rt.posted_received, 0) AS posted_pz_received,
    COALESCE(rt.draft_receipt_quantity, 0) AS draft_pz_quantity,
    GREATEST(0, poi.quantity_ordered - poi.quantity_received) AS remaining_to_receive,
    COALESCE(lt.active_link_allocated, 0) AS linked_demand_allocated,
    COALESCE(lt.active_link_received, 0) AS linked_demand_received,
    COALESCE(lt.active_link_count, 0) AS active_demand_link_count,
    CASE
        WHEN po.status = 'CANCELLED'
        OR po.is_active <> 1
        OR poi.is_active <> 1 THEN 0
        ELSE GREATEST(0, poi.quantity_ordered - poi.quantity_received)
    END AS pending_not_cancelled_quantity
FROM purchase_orders po
    JOIN purchase_order_items poi ON poi.purchase_order_id = po.id
    JOIN target_products p ON p.id = poi.part_id
    AND p.company_id = po.company_id
    JOIN params x ON x.company_id = po.company_id
    LEFT JOIN receipt_totals rt ON rt.purchase_order_item_id = poi.id
    LEFT JOIN link_totals lt ON lt.purchase_order_item_id = poi.id
WHERE (
        x.branch_id IS NULL
        OR po.branch_id = x.branch_id
    )
ORDER BY p.code,
    po.branch_id,
    po.po_number,
    poi.id;
/* 6b. Detailed PZ rows, including unlinked receipts, so demand_id and PO-item
 attribution can be checked without multiplying totals in query 6a. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
seed_demands AS (
    SELECT d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
)
SELECT gr.id AS goods_receipt_id,
    gr.company_id,
    gr.branch_id,
    gr.receipt_number,
    gr.receipt_date,
    gr.status AS receipt_status,
    gr.purchase_order_id,
    po.po_number,
    gri.id AS goods_receipt_item_id,
    gri.inventory_item_id,
    p.code AS product_code,
    gri.purchase_order_item_id,
    gri.demand_id,
    gri.quantity_ordered,
    gri.quantity_received,
    gri.is_active AS receipt_item_active,
    gr.is_active AS receipt_active,
    gr.created_at,
    gr.updated_at
FROM goods_receipts gr
    JOIN goods_receipt_items gri ON gri.goods_receipt_id = gr.id
    JOIN target_products p ON p.id = gri.inventory_item_id
    AND p.company_id = gr.company_id
    LEFT JOIN purchase_orders po ON po.id = gr.purchase_order_id
    AND po.company_id = gr.company_id
    JOIN params x ON x.company_id = gr.company_id
WHERE (
        x.branch_id IS NULL
        OR gr.branch_id = x.branch_id
    )
ORDER BY p.code,
    gr.branch_id,
    gr.receipt_date,
    gr.receipt_number,
    gri.id;
/* 6c. Demand-link attribution detail. Link rows carry allocated/received values;
 PO line receipt totals are reported separately and must not be added to these. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
seed_demands AS (
    SELECT d.id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
)
SELECT l.id AS demand_link_id,
    l.is_active AS link_active,
    po.company_id AS purchase_order_company_id,
    poi.id AS purchase_order_item_id,
    po.id AS purchase_order_id,
    po.po_number,
    po.branch_id AS purchase_order_branch,
    po.status AS purchase_order_status,
    poi.part_id AS inventory_item_id,
    p.code AS product_code,
    l.part_demand_id,
    d.service_order_id,
    d.service_order_item_id,
    d.branch_id AS demand_branch,
    d.status AS demand_status,
    l.allocated_quantity,
    l.received_quantity,
    GREATEST(0, l.allocated_quantity - l.received_quantity) AS link_remaining,
    d.requested_quantity,
    d.reserved_quantity,
    d.missing_quantity
FROM purchase_order_demand_links l
    JOIN purchase_order_items poi ON poi.id = l.purchase_order_item_id
    JOIN purchase_orders po ON po.id = poi.purchase_order_id
    JOIN target_products p ON p.id = poi.part_id
    AND p.company_id = po.company_id
    LEFT JOIN part_demands d ON d.id = l.part_demand_id
    JOIN params x ON x.company_id = po.company_id
WHERE (
        x.branch_id IS NULL
        OR po.branch_id = x.branch_id
    )
ORDER BY p.code,
    po.branch_id,
    po.po_number,
    poi.id,
    l.id;
/* 7. CONSISTENCY CALCULATION PER TARGET DEMAND.
 Aggregates are precomputed separately to avoid 1:many join multiplication.
 Used quantity counts only active POSTED RW lines explicitly linked by
 part_demand_id, plus legacy lines with NULL demand_id and exact item ID.
 A conflicting linked RW row is flagged rather than attributed by order/product.
 Reservation reconciliation follows consistency.py. A demand linked to a
 position uses that exact position's reserved_quantity. A demand with no
 position can use the order/product hold only if no matching active PART item
 exists. Legacy reservation IDs are mapped through inventory_parts.part_code,
 never equated to inventory_items.id. */
WITH params AS (
    SELECT CAST(0 AS UNSIGNED) AS company_id,
        CAST(NULL AS UNSIGNED) AS branch_id
),
wanted_demand_ids AS (
    SELECT 1 AS id
    UNION ALL
    SELECT 2
    UNION ALL
    SELECT 3
    UNION ALL
    SELECT 4
    UNION ALL
    SELECT 5
    UNION ALL
    SELECT 6
    UNION ALL
    SELECT 7
),
wanted_product_codes AS (
    SELECT 'D009ZH001' AS code
    UNION ALL
    SELECT 'SMK-PART-846493'
),
wanted_order_numbers AS (
    SELECT 'ZL/2026/000008' AS order_number
    UNION ALL
    SELECT 'ZL/2026/000007'
    UNION ALL
    SELECT 'ZL/2026/000006'
    UNION ALL
    SELECT 'ZL/2026/000005'
    UNION ALL
    SELECT 'SO-TL-1785761390904'
),
seed_demands AS (
    SELECT d.id,
        d.service_order_id,
        d.inventory_item_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
    WHERE d.id IN (
            SELECT id
            FROM wanted_demand_ids
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
target_products AS (
    SELECT DISTINCT i.id,
        i.company_id,
        i.code
    FROM inventory_items i
        JOIN params x ON x.company_id = i.company_id
    WHERE i.code IN (
            SELECT code
            FROM wanted_product_codes
        )
        OR i.id IN (
            SELECT inventory_item_id
            FROM seed_demands
        )
),
target_orders AS (
    SELECT DISTINCT so.id,
        so.company_id,
        so.order_number
    FROM service_orders so
        JOIN params x ON x.company_id = so.company_id
    WHERE so.order_number IN (
            SELECT order_number
            FROM wanted_order_numbers
        )
        OR so.id IN (
            SELECT service_order_id
            FROM seed_demands
        )
),
target_demands AS (
    SELECT d.*,
        so.branch_id AS service_order_branch_id
    FROM part_demands d
        JOIN params x ON x.company_id = d.company_id
        JOIN target_products p ON p.id = d.inventory_item_id
        AND p.company_id = d.company_id
        LEFT JOIN service_orders so ON so.id = d.service_order_id
        AND so.company_id = d.company_id
    WHERE (
            d.id IN (
                SELECT id
                FROM wanted_demand_ids
            )
            OR d.service_order_id IN (
                SELECT id
                FROM target_orders
            )
        )
        AND (
            x.branch_id IS NULL
            OR d.branch_id = x.branch_id
        )
),
canonical_totals AS (
    SELECT r.company_id,
        r.branch_id,
        so.branch_id AS order_branch_id,
        r.service_order_id,
        r.part_id AS inventory_item_id,
        SUM(r.quantity) AS total_reserved,
        COUNT(*) AS row_count,
        SUM(
            CASE
                WHEN r.branch_id <=> so.branch_id THEN 0
                ELSE 1
            END
        ) AS branch_mismatch_rows
    FROM service_order_part_reservations r
        JOIN service_orders so ON so.id = r.service_order_id
        AND so.company_id = r.company_id
        JOIN target_products p ON p.id = r.part_id
        AND p.company_id = r.company_id
    WHERE r.is_active = 1
        AND r.status = 'RESERVED'
    GROUP BY r.company_id,
        r.branch_id,
        so.branch_id,
        r.service_order_id,
        r.part_id
),
legacy_candidates AS (
    SELECT ir.id,
        ir.company_id,
        ir.branch_id,
        so.branch_id AS order_branch_id,
        ir.service_order_id,
        ir.quantity,
        ir.status,
        ir.is_active,
        ip.part_code,
        (
            SELECT COUNT(*)
            FROM inventory_items ii
            WHERE ii.company_id = ir.company_id
                AND ii.code = ip.part_code
        ) AS map_count,
        CASE
            WHEN (
                SELECT COUNT(*)
                FROM inventory_items ii
                WHERE ii.company_id = ir.company_id
                    AND ii.code = ip.part_code
            ) = 1 THEN (
                SELECT MAX(ii.id)
                FROM inventory_items ii
                WHERE ii.company_id = ir.company_id
                    AND ii.code = ip.part_code
            )
            ELSE NULL
        END AS mapped_item_id
    FROM inventory_reservations ir
        JOIN inventory_parts ip ON ip.id = ir.inventory_item_id
        AND ip.company_id = ir.company_id
        JOIN service_orders so ON so.id = ir.service_order_id
        AND so.company_id = ir.company_id
        LEFT JOIN target_orders target_so ON target_so.id = ir.service_order_id
        AND target_so.company_id = ir.company_id
        JOIN params x ON x.company_id = ir.company_id
    WHERE (
            EXISTS (
                SELECT 1
                FROM target_products tp
                WHERE tp.company_id = ir.company_id
                    AND tp.code = ip.part_code
            )
            OR target_so.id IS NOT NULL
        )
        AND (
            x.branch_id IS NULL
            OR so.branch_id = x.branch_id
        )
),
legacy_mapping_issues AS (
    SELECT lc.company_id,
        lc.order_branch_id,
        lc.service_order_id,
        lc.part_code,
        COUNT(*) AS issue_rows,
        GROUP_CONCAT(
            DISTINCT COALESCE(CAST(lc.branch_id AS CHAR), 'NULL')
            ORDER BY COALESCE(CAST(lc.branch_id AS CHAR), 'NULL') SEPARATOR ', '
        ) AS source_branch_ids
    FROM legacy_candidates lc
    WHERE lc.is_active = 1
        AND lc.status = 'RESERVED'
        AND lc.map_count <> 1
    GROUP BY lc.company_id,
        lc.order_branch_id,
        lc.service_order_id,
        lc.part_code
),
legacy_totals AS (
    SELECT lc.company_id,
        lc.branch_id,
        so.branch_id AS order_branch_id,
        lc.service_order_id,
        lc.mapped_item_id AS inventory_item_id,
        SUM(lc.quantity) AS total_reserved,
        COUNT(*) AS row_count,
        SUM(
            CASE
                WHEN lc.branch_id <=> so.branch_id THEN 0
                ELSE 1
            END
        ) AS branch_mismatch_rows
    FROM legacy_candidates lc
        JOIN service_orders so ON so.id = lc.service_order_id
        AND so.company_id = lc.company_id
    WHERE lc.is_active = 1
        AND lc.status = 'RESERVED'
        AND lc.map_count = 1
        AND lc.branch_id <=> so.branch_id
    GROUP BY lc.company_id,
        lc.branch_id,
        so.branch_id,
        lc.service_order_id,
        lc.mapped_item_id
),
item_totals AS (
    SELECT oi.company_id,
        oi.branch_id,
        so.branch_id AS order_branch_id,
        oi.service_order_id,
        oi.item_id AS inventory_item_id,
        SUM(oi.reserved_quantity) AS total_reserved,
        COUNT(*) AS active_items,
        SUM(
            CASE
                WHEN oi.branch_id <=> so.branch_id THEN 0
                ELSE 1
            END
        ) AS branch_mismatch_rows
    FROM service_order_items oi
        JOIN service_orders so ON so.id = oi.service_order_id
        AND so.company_id = oi.company_id
    WHERE oi.is_active = 1
        AND oi.item_type = 'PART'
        AND oi.branch_id <=> so.branch_id
    GROUP BY oi.company_id,
        oi.branch_id,
        so.branch_id,
        oi.service_order_id,
        oi.item_id
),
reservation_branch_mismatch_totals AS (
    SELECT mismatches.company_id,
        mismatches.branch_id,
        mismatches.service_order_id,
        mismatches.inventory_item_id,
        COUNT(*) AS mismatch_rows
    FROM (
            SELECT r.company_id,
                so.branch_id,
                r.service_order_id,
                r.part_id AS inventory_item_id
            FROM service_order_part_reservations r
                JOIN service_orders so ON so.id = r.service_order_id
                AND so.company_id = r.company_id
                JOIN target_products p ON p.id = r.part_id
                AND p.company_id = r.company_id
            WHERE r.is_active = 1
                AND r.status = 'RESERVED'
                AND NOT (r.branch_id <=> so.branch_id)
            UNION ALL
            SELECT lc.company_id,
                lc.order_branch_id,
                lc.service_order_id,
                lc.mapped_item_id
            FROM legacy_candidates lc
            WHERE lc.is_active = 1
                AND lc.status = 'RESERVED'
                AND lc.map_count = 1
                AND NOT (lc.branch_id <=> lc.order_branch_id)
            UNION ALL
            SELECT oi.company_id,
                so.branch_id,
                oi.service_order_id,
                oi.item_id
            FROM service_order_items oi
                JOIN service_orders so ON so.id = oi.service_order_id
                AND so.company_id = oi.company_id
                JOIN target_products p ON p.id = oi.item_id
                AND p.company_id = oi.company_id
            WHERE oi.is_active = 1
                AND oi.item_type = 'PART'
                AND NOT (oi.branch_id <=> so.branch_id)
        ) mismatches
    GROUP BY mismatches.company_id,
        mismatches.branch_id,
        mismatches.service_order_id,
        mismatches.inventory_item_id
),
same_allocation_demands AS (
    SELECT d.company_id,
        d.branch_id,
        d.service_order_id,
        d.inventory_item_id,
        d.service_order_item_id,
        COUNT(*) AS demand_count
    FROM part_demands d
        JOIN target_products p ON p.id = d.inventory_item_id
        AND p.company_id = d.company_id
    WHERE d.is_active = 1
        AND d.status <> 'CANCELLED'
    GROUP BY d.company_id,
        d.branch_id,
        d.service_order_id,
        d.inventory_item_id,
        d.service_order_item_id
),
rw_by_demand AS (
    SELECT d.id AS demand_id,
        SUM(
            CASE
                WHEN si.id IS NOT NULL
                AND si.company_id = d.company_id
                AND si.service_order_id = d.service_order_id
                AND si.branch_id <=> d.branch_id
                AND si.status = 'POSTED'
                AND si.is_active = 1
                AND sii.is_active = 1
                AND sii.inventory_item_id = d.inventory_item_id
                AND (
                    sii.part_demand_id = d.id
                    OR (
                        sii.part_demand_id IS NULL
                        AND d.service_order_item_id IS NOT NULL
                        AND sii.service_order_item_id = d.service_order_item_id
                    )
                ) THEN sii.quantity_issued
                ELSE 0
            END
        ) AS used_quantity,
        SUM(
            CASE
                WHEN sii.id IS NOT NULL
                AND si.status = 'POSTED'
                AND si.is_active = 1
                AND sii.is_active = 1
                AND (
                    (
                        sii.part_demand_id = d.id
                        AND (
                            sii.inventory_item_id <> d.inventory_item_id
                            OR NOT (
                                sii.service_order_item_id <=> d.service_order_item_id
                            )
                        )
                    )
                    OR (
                        sii.part_demand_id IS NULL
                        AND d.service_order_item_id IS NOT NULL
                        AND sii.service_order_item_id = d.service_order_item_id
                        AND NOT (sii.inventory_item_id <=> d.inventory_item_id)
                    )
                    OR (
                        sii.service_order_item_id = d.service_order_item_id
                        AND sii.part_demand_id IS NOT NULL
                        AND sii.part_demand_id <> d.id
                    )
                    OR si.company_id <> d.company_id
                    OR si.service_order_id <> d.service_order_id
                    OR NOT (si.branch_id <=> d.branch_id)
                ) THEN 1
                ELSE 0
            END
        ) AS invalid_rw_lines,
        SUM(
            CASE
                WHEN sii.id IS NOT NULL
                AND si.status = 'POSTED'
                AND si.is_active = 1
                AND sii.is_active = 1
                AND (
                    sii.part_demand_id = d.id
                    OR (
                        sii.part_demand_id IS NULL
                        AND d.service_order_item_id IS NOT NULL
                        AND sii.service_order_item_id = d.service_order_item_id
                    )
                ) THEN 1
                ELSE 0
            END
        ) AS attributed_rw_lines
    FROM target_demands d
        LEFT JOIN stock_issue_items sii ON sii.part_demand_id = d.id
        OR (
            sii.part_demand_id IS NULL
            AND d.service_order_item_id IS NOT NULL
            AND sii.service_order_item_id = d.service_order_item_id
        )
        LEFT JOIN stock_issues si ON si.id = sii.stock_issue_id
    GROUP BY d.id
),
rw_conflicts AS (
    SELECT d.id AS demand_id,
        COUNT(*) AS conflicting_lines
    FROM target_demands d
        JOIN stock_issue_items sii ON sii.part_demand_id = d.id
        OR (
            d.service_order_item_id IS NOT NULL
            AND sii.service_order_item_id = d.service_order_item_id
        )
        JOIN stock_issues si ON si.id = sii.stock_issue_id
    WHERE si.status = 'POSTED'
        AND si.company_id = d.company_id
        AND si.service_order_id = d.service_order_id
        AND si.branch_id <=> d.branch_id
        AND si.is_active = 1
        AND sii.is_active = 1
        AND (
            (
                sii.part_demand_id IS NOT NULL
                AND sii.part_demand_id <> d.id
            )
            OR (
                sii.part_demand_id IS NULL
                AND d.service_order_item_id IS NOT NULL
                AND sii.service_order_item_id = d.service_order_item_id
                AND NOT (sii.inventory_item_id <=> d.inventory_item_id)
            )
            OR (
                sii.part_demand_id = d.id
                AND (
                    sii.inventory_item_id <> d.inventory_item_id
                    OR NOT (
                        sii.service_order_item_id <=> d.service_order_item_id
                    )
                )
            )
        )
    GROUP BY d.id
),
reservation_state AS (
    SELECT d.id AS demand_id,
        d.company_id,
        d.service_order_id,
        d.inventory_item_id,
        d.service_order_item_id,
        soi.id AS linked_item_id,
        soi.item_type AS linked_item_type,
        soi.item_id AS linked_item_product_id,
        soi.company_id AS linked_item_company_id,
        soi.branch_id AS linked_item_branch_id,
        soi.is_active AS linked_item_active,
        soi.quantity AS item_quantity,
        soi.reserved_quantity AS item_reserved,
        soi.used_quantity AS item_used,
        soi.returned_quantity AS item_returned,
        COALESCE(it.active_items, 0) AS active_item_count,
        COALESCE(it.total_reserved, 0) AS item_reserved_total,
        COALESCE(bm.mismatch_rows, 0) AS branch_mismatch_rows,
        COALESCE(cd.total_reserved, 0) AS canonical_reserved,
        COALESCE(cd.row_count, 0) AS canonical_row_count,
        COALESCE(ld.total_reserved, 0) AS legacy_reserved,
        COALESCE(ld.row_count, 0) AS legacy_row_count,
        COALESCE(bm.mismatch_rows, 0) AS reservation_branch_mismatches,
        CASE
            WHEN COALESCE(cd.row_count, 0) > 0
            AND COALESCE(ld.row_count, 0) > 0
            AND cd.total_reserved <> ld.total_reserved THEN 1
            ELSE 0
        END AS mirror_mismatch,
        CASE
            WHEN COALESCE(cd.row_count, 0) > 0 THEN cd.total_reserved
            WHEN COALESCE(ld.row_count, 0) > 0 THEN ld.total_reserved
            ELSE 0
        END AS effective_order_hold,
        COALESCE(lmi.issue_rows, 0) AS legacy_mapping_issue_rows,
        lmi.source_branch_ids AS legacy_mapping_issue_source_branch_ids,
        CASE
            WHEN NOT (d.branch_id <=> d.service_order_branch_id) THEN NULL
            WHEN d.service_order_item_id IS NOT NULL
            AND soi.id IS NOT NULL
            AND soi.company_id = d.company_id
            AND soi.branch_id <=> d.branch_id
            AND soi.service_order_id = d.service_order_id
            AND soi.item_type = 'PART'
            AND soi.item_id = d.inventory_item_id
            AND soi.is_active = 1 THEN soi.reserved_quantity
            WHEN d.service_order_item_id IS NULL
            AND COALESCE(it.active_items, 0) = 0 THEN CASE
                WHEN COALESCE(cd.row_count, 0) > 0 THEN cd.total_reserved
                WHEN COALESCE(ld.row_count, 0) > 0 THEN ld.total_reserved
                ELSE 0
            END
            ELSE NULL
        END AS actual_reserved
    FROM target_demands d
        LEFT JOIN target_products demand_product ON demand_product.id = d.inventory_item_id
        AND demand_product.company_id = d.company_id
        LEFT JOIN service_order_items soi ON soi.id = d.service_order_item_id
        LEFT JOIN canonical_totals cd ON cd.company_id = d.company_id
        AND cd.branch_id <=> d.branch_id
        AND cd.order_branch_id <=> d.branch_id
        AND cd.service_order_id = d.service_order_id
        AND cd.inventory_item_id = d.inventory_item_id
        LEFT JOIN legacy_totals ld ON ld.company_id = d.company_id
        AND ld.branch_id <=> d.branch_id
        AND ld.order_branch_id <=> d.branch_id
        AND ld.service_order_id = d.service_order_id
        AND ld.inventory_item_id = d.inventory_item_id
        LEFT JOIN item_totals it ON it.company_id = d.company_id
        AND it.branch_id <=> d.branch_id
        AND it.order_branch_id <=> d.branch_id
        AND it.service_order_id = d.service_order_id
        AND it.inventory_item_id = d.inventory_item_id
        LEFT JOIN reservation_branch_mismatch_totals bm ON bm.company_id = d.company_id
        AND bm.branch_id <=> d.branch_id
        AND bm.service_order_id = d.service_order_id
        AND bm.inventory_item_id = d.inventory_item_id
        LEFT JOIN legacy_mapping_issues lmi ON lmi.company_id = d.company_id
        AND lmi.order_branch_id <=> d.branch_id
        AND lmi.service_order_id = d.service_order_id
        AND lmi.part_code = demand_product.code
),
demand_metrics AS (
    SELECT d.*,
        rs.linked_item_id,
        rs.linked_item_type,
        rs.linked_item_product_id,
        rs.linked_item_company_id,
        rs.linked_item_branch_id,
        rs.linked_item_active,
        rs.item_quantity,
        rs.item_reserved,
        rs.item_used,
        rs.item_returned,
        rs.active_item_count,
        rs.item_reserved_total,
        rs.canonical_reserved,
        rs.canonical_row_count,
        rs.legacy_reserved,
        rs.legacy_row_count,
        rs.reservation_branch_mismatches,
        rs.mirror_mismatch,
        rs.effective_order_hold,
        rs.actual_reserved,
        rs.legacy_mapping_issue_rows,
        rs.legacy_mapping_issue_source_branch_ids,
        COALESCE(rw.used_quantity, 0) AS rw_used,
        COALESCE(rw.invalid_rw_lines, 0) AS invalid_rw_lines,
        COALESCE(rw.attributed_rw_lines, 0) AS attributed_rw_lines,
        COALESCE(rc.conflicting_lines, 0) AS conflicting_rw_lines,
        COALESCE(sd.demand_count, 0) AS same_allocation_demand_count,
        CASE
            WHEN NOT (d.branch_id <=> d.service_order_branch_id) THEN 1
            ELSE 0
        END AS demand_order_branch_mismatch,
        CASE
            WHEN d.service_order_item_id IS NOT NULL
            AND (
                rs.linked_item_id IS NULL
                OR rs.linked_item_company_id <> d.company_id
                OR NOT (rs.linked_item_branch_id <=> d.branch_id)
                OR rs.linked_item_type <> 'PART'
                OR rs.linked_item_product_id <> d.inventory_item_id
                OR rs.linked_item_active <> 1
            ) THEN 1
            ELSE 0
        END AS invalid_item_link,
        CASE
            WHEN rs.linked_item_id IS NOT NULL
            AND COALESCE(rs.item_used, 0) <> COALESCE(rw.used_quantity, 0) THEN 1
            ELSE 0
        END AS rw_item_mismatch,
        CASE
            WHEN (
                rs.canonical_row_count > 0
                AND rs.active_item_count > 0
                AND rs.item_reserved_total <> rs.canonical_reserved
            )
            OR (
                rs.canonical_row_count = 0
                AND rs.legacy_row_count > 0
                AND rs.active_item_count > 0
                AND rs.item_reserved_total <> rs.legacy_reserved
            )
            OR (
                rs.canonical_row_count > 0
                AND rs.legacy_row_count > 0
                AND rs.canonical_reserved <> rs.legacy_reserved
            )
            OR rs.legacy_mapping_issue_rows > 0
            OR rs.reservation_branch_mismatches > 0 THEN 1
            ELSE 0
        END AS reservation_mismatch
    FROM target_demands d
        JOIN reservation_state rs ON rs.demand_id = d.id
        LEFT JOIN rw_by_demand rw ON rw.demand_id = d.id
        LEFT JOIN rw_conflicts rc ON rc.demand_id = d.id
        LEFT JOIN same_allocation_demands sd ON sd.company_id = d.company_id
        AND sd.branch_id <=> d.branch_id
        AND sd.service_order_id = d.service_order_id
        AND sd.inventory_item_id = d.inventory_item_id
        AND sd.service_order_item_id <=> d.service_order_item_id
),
calculated AS (
    SELECT dm.*,
        CASE
            WHEN dm.actual_reserved IS NULL
            OR dm.demand_order_branch_mismatch = 1
            OR dm.invalid_item_link = 1
            OR dm.reservation_mismatch = 1
            OR dm.same_allocation_demand_count > 1
            OR dm.invalid_rw_lines > 0
            OR dm.conflicting_rw_lines > 0
            OR dm.rw_item_mismatch = 1 THEN NULL
            ELSE GREATEST(
                0,
                dm.requested_quantity - dm.actual_reserved - dm.rw_used
            )
        END AS calculated_missing
    FROM demand_metrics dm
)
SELECT c.id AS demand_id,
    c.company_id,
    c.branch_id,
    c.service_order_branch_id,
    c.service_order_id,
    so.order_number,
    p.code AS product_code,
    c.inventory_item_id,
    c.service_order_item_id,
    c.linked_item_type,
    c.linked_item_product_id,
    c.item_quantity,
    c.item_reserved,
    c.item_used,
    c.item_returned,
    c.requested_quantity,
    c.reserved_quantity AS saved_reserved,
    c.missing_quantity AS saved_missing,
    c.status AS saved_status,
    c.is_active,
    c.created_at,
    c.updated_at,
    c.actual_reserved AS calculated_reserved,
    c.canonical_reserved AS active_canonical_hold_total,
    c.legacy_reserved AS mapped_active_legacy_hold_total,
    c.item_reserved_total AS active_order_item_reserved_total,
    c.effective_order_hold,
    c.legacy_mapping_issue_rows,
    c.legacy_mapping_issue_source_branch_ids,
    c.rw_used AS posted_rw_used_once,
    c.attributed_rw_lines,
    c.invalid_rw_lines,
    c.conflicting_rw_lines,
    c.invalid_item_link,
    c.demand_order_branch_mismatch,
    c.rw_item_mismatch,
    c.reservation_branch_mismatches,
    c.reservation_mismatch,
    c.same_allocation_demand_count,
    c.calculated_missing,
    CASE
        WHEN c.calculated_missing IS NULL THEN 'WYMAGA UZGODNIENIA'
        WHEN c.reserved_quantity <> c.actual_reserved THEN 'SAVED_RESERVED_MISMATCH'
        WHEN c.missing_quantity <> c.calculated_missing THEN 'SAVED_MISSING_MISMATCH'
        WHEN c.status = 'DELIVERED'
        AND c.calculated_missing > 0 THEN 'DELIVERED_WITH_POSITIVE_MISSING'
        WHEN c.status = 'DELIVERED'
        AND c.calculated_missing = 0 THEN 'DELIVERED_CONSISTENT'
        WHEN c.calculated_missing = 0 THEN 'NO_MISSING_STATUS_REMAINS_AS_SAVED'
        ELSE 'OPEN_MISSING_STATUS_REMAINS_AS_SAVED'
    END AS diagnostic_flag,
    CASE
        WHEN c.calculated_missing IS NULL THEN 'WYMAGA UZGODNIENIA'
        WHEN c.status = 'DELIVERED'
        AND c.calculated_missing > 0 THEN 'TO_ORDER after synchronize'
        ELSE c.status
    END AS status_after_consistency_sync
FROM calculated c
    JOIN inventory_items p ON p.id = c.inventory_item_id
    AND p.company_id = c.company_id
    LEFT JOIN service_orders so ON so.id = c.service_order_id
    AND so.company_id = c.company_id
ORDER BY p.code,
    so.order_number,
    c.id;