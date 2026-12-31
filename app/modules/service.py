from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from flask import current_app
from sqlalchemy import inspect, select

from app.core.security import record_audit_event
from app.extensions import db
from app.models.company import Company
from app.models.company_module import CompanyModule

MODULE_ORDERS = "ORDERS"
MODULE_ESTIMATES = "ESTIMATES"
MODULE_INVENTORY = "INVENTORY"
MODULE_CODES = (MODULE_ORDERS, MODULE_ESTIMATES, MODULE_INVENTORY)
MODULE_LABELS = {
    MODULE_ORDERS: "Zlecenia",
    MODULE_ESTIMATES: "Wyceny",
    MODULE_INVENTORY: "Magazyn",
}


class ModuleActivationError(Exception):
    pass


class CompanyModuleService:
    def module_states(
        self, company_id: int, *, lock: bool = False
    ) -> dict[str, CompanyModule | None]:
        statement = select(CompanyModule).where(CompanyModule.company_id == company_id)
        if lock:
            statement = statement.with_for_update()
        rows = {row.module_code: row for row in db.session.scalars(statement).all()}
        return {code: rows.get(code) for code in MODULE_CODES}

    def is_enabled(self, company_id: int, module_code: str) -> bool:
        if module_code not in MODULE_CODES:
            return False
        if not self._table_available():
            return False
        return (
            db.session.scalar(
                select(CompanyModule.is_enabled)
                .where(
                    CompanyModule.company_id == company_id, CompanyModule.module_code == module_code
                )
                .limit(1)
            )
            is True
        )

    def set_enabled(
        self,
        *,
        company_id: int,
        module_code: str,
        enabled: bool,
        actor: Any,
        disable_estimates: bool = False,
        ip_address: str | None = None,
    ) -> bool:
        if module_code not in MODULE_CODES:
            raise ModuleActivationError("Nieznany moduł.")
        company = db.session.scalar(
            select(Company.id).where(Company.id == company_id).with_for_update()
        )
        if company is None:
            raise ModuleActivationError("Nie znaleziono firmy.")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        states = self.module_states(company_id, lock=True)
        estimates_enabled = bool(states[MODULE_ESTIMATES] and states[MODULE_ESTIMATES].is_enabled)
        orders_enabled = bool(states[MODULE_ORDERS] and states[MODULE_ORDERS].is_enabled)

        if module_code == MODULE_ESTIMATES and enabled and not orders_enabled:
            raise ModuleActivationError("Moduł Wyceny wymaga aktywnego modułu Zlecenia.")
        if (
            module_code == MODULE_ORDERS
            and not enabled
            and estimates_enabled
            and not disable_estimates
        ):
            raise ModuleActivationError("Najpierw potwierdź jednoczesne wyłączenie modułu Wyceny.")

        changed: list[tuple[str, bool]] = []
        if module_code == MODULE_ORDERS and not enabled and estimates_enabled and disable_estimates:
            self._set_row(
                states[MODULE_ESTIMATES], company_id, MODULE_ESTIMATES, False, actor.id, now
            )
            changed.append((MODULE_ESTIMATES, False))
        self._set_row(states[module_code], company_id, module_code, enabled, actor.id, now)
        changed.append((module_code, enabled))

        for code, new_state in changed:
            old_state = bool(states[code] and states[code].is_enabled)
            record_audit_event(
                action="COMPANY_MODULE_ENABLED" if new_state else "COMPANY_MODULE_DISABLED",
                actor=actor,
                company_id=company_id,
                object_type="CompanyModule",
                object_id=f"{company_id}:{code}",
                description=f"Firma={company_id}; moduł={code}; poprzedni={old_state}; nowy={new_state}",
                ip_address=ip_address,
            )
        db.session.commit()
        return enabled

    def _set_row(
        self,
        row: CompanyModule | None,
        company_id: int,
        code: str,
        enabled: bool,
        actor_id: int,
        now: datetime,
    ) -> None:
        if row is None:
            row = CompanyModule(company_id=company_id, module_code=code)
            db.session.add(row)
        row.is_enabled = enabled
        row.changed_by = actor_id
        row.updated_at = now
        if enabled:
            row.enabled_at = now
            row.disabled_at = None
        else:
            row.disabled_at = now

    def _table_available(self) -> bool:
        try:
            return inspect(db.session.connection()).has_table("company_modules")
        except Exception:
            return False


company_module_service = CompanyModuleService()
