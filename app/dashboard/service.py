from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.customer import Customer
from app.models.device import Device
from app.models.part_demand import PartDemand
from app.models.service_order import ServiceOrder


@dataclass(frozen=True)
class DashboardStats:
    """Aggregated counters displayed in dashboard statistic tiles."""

    customers_count: int
    devices_count: int
    active_repairs_count: int
    completed_repairs_count: int
    new_reports_today_count: int
    new_purchase_requests_count: int
    pending_purchase_requests_count: int
    ordered_purchase_requests_count: int
    awaiting_delivery_purchase_requests_count: int


@dataclass(frozen=True)
class DashboardData:
    """Data container used by dashboard view rendering."""

    stats: DashboardStats
    recent_customers: list[Customer]
    recent_repairs: list[dict[str, Any]]
    repairs_module_available: bool


class DashboardService:
    """Company-scoped read-only data provider for dashboard presentation."""

    _COMPLETED_ORDER_STATUSES = ("ISSUED", "CANCELLED", "CLOSED")

    def get_dashboard_data(self, *, company_id: int) -> DashboardData:
        """Build the dashboard from explicit company-scoped model queries."""

        orders_available = inspect(db.engine).has_table(ServiceOrder.__tablename__)
        stats = DashboardStats(
            customers_count=self._count_customers(company_id),
            devices_count=self._count_devices(company_id),
            active_repairs_count=self._count_active_repairs(company_id) if orders_available else 0,
            completed_repairs_count=(
                self._count_completed_repairs(company_id) if orders_available else 0
            ),
            new_reports_today_count=(
                self._count_new_reports_today(company_id) if orders_available else 0
            ),
            new_purchase_requests_count=self._count_purchase_requests("NEW", company_id),
            pending_purchase_requests_count=self._count_purchase_requests("APPROVED", company_id),
            ordered_purchase_requests_count=self._count_purchase_requests("ORDERED", company_id),
            awaiting_delivery_purchase_requests_count=self._count_purchase_requests(
                "RECEIVED", company_id
            ),
        )
        return DashboardData(
            stats=stats,
            recent_customers=self._get_recent_customers(limit=10, company_id=company_id),
            recent_repairs=(
                self._get_recent_repairs(limit=10, company_id=company_id)
                if orders_available
                else []
            ),
            repairs_module_available=orders_available,
        )

    def _count_customers(self, company_id: int) -> int:
        if not self._has_table(Customer.__tablename__):
            return 0
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(Customer)
                .where(Customer.company_id == company_id, Customer.is_active.is_(True))
            )
            or 0
        )

    def _count_devices(self, company_id: int) -> int:
        if not self._has_table(Device.__tablename__):
            return 0
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(Device)
                .where(Device.company_id == company_id, Device.is_active.is_(True))
            )
            or 0
        )

    def _get_recent_customers(self, *, limit: int, company_id: int) -> list[Customer]:
        if not self._has_table(Customer.__tablename__):
            return []
        return list(
            db.session.scalars(
                select(Customer)
                .where(Customer.company_id == company_id, Customer.is_active.is_(True))
                .order_by(Customer.created_at.desc(), Customer.id.desc())
                .limit(limit)
            ).all()
        )

    def _count_active_repairs(self, company_id: int) -> int:
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(ServiceOrder)
                .where(
                    ServiceOrder.company_id == company_id,
                    ServiceOrder.is_active.is_(True),
                    ServiceOrder.status.notin_(self._COMPLETED_ORDER_STATUSES),
                )
            )
            or 0
        )

    def _count_completed_repairs(self, company_id: int) -> int:
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(ServiceOrder)
                .where(
                    ServiceOrder.company_id == company_id,
                    ServiceOrder.is_active.is_(True),
                    ServiceOrder.status.in_(self._COMPLETED_ORDER_STATUSES),
                )
            )
            or 0
        )

    def _count_new_reports_today(self, company_id: int) -> int:
        start = datetime.combine(date.today(), time.min)
        end = start + timedelta(days=1)
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(ServiceOrder)
                .where(
                    ServiceOrder.company_id == company_id,
                    ServiceOrder.is_active.is_(True),
                    ServiceOrder.created_at >= start,
                    ServiceOrder.created_at < end,
                )
            )
            or 0
        )

    def _count_purchase_requests(self, status: str, company_id: int) -> int:
        if not self._has_table(PartDemand.__tablename__):
            return 0
        status_map = {
            "APPROVED": "IN_PURCHASE",
            "RECEIVED": "DELIVERED",
        }
        demand_status = status_map.get(status, status)
        return int(
            db.session.scalar(
                select(func.count())
                .select_from(PartDemand)
                .where(
                    PartDemand.company_id == company_id,
                    PartDemand.status == demand_status,
                    PartDemand.is_active.is_(True),
                )
            )
            or 0
        )

    def _get_recent_repairs(self, *, limit: int, company_id: int) -> list[dict[str, Any]]:
        rows = db.session.scalars(
            select(ServiceOrder)
            .options(selectinload(ServiceOrder.customer))
            .where(ServiceOrder.company_id == company_id, ServiceOrder.is_active.is_(True))
            .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id.desc())
            .limit(limit)
        ).all()
        return [
            {
                "number": row.order_number or row.id,
                "customer": row.customer.full_name if row.customer is not None else "-",
                "status": row.status or "-",
                "created_at": row.created_at,
            }
            for row in rows
        ]

    def _has_table(self, table_name: str) -> bool:
        return inspect(db.engine).has_table(table_name)
