from __future__ import annotations

from typing import Any

from flask import request
from flask_login import current_user
from sqlalchemy import func, or_, select

from app.core.security import record_audit_event
from app.extensions import db
from app.models.company import Company
from app.models.user import User


class PlatformCompanyService:
    def dashboard(self) -> dict[str, Any]:
        total = int(db.session.scalar(select(func.count()).select_from(Company)) or 0)
        active = int(
            db.session.scalar(
                select(func.count()).select_from(Company).where(Company.is_active.is_(True))
            )
            or 0
        )
        users = int(
            db.session.scalar(
                select(func.count()).select_from(User).where(User.company_id.is_not(None))
            )
            or 0
        )
        recent = list(
            db.session.scalars(
                select(Company).order_by(Company.created_at.desc(), Company.id.desc()).limit(10)
            ).all()
        )
        return {
            "companies_total": total,
            "companies_active": active,
            "companies_inactive": total - active,
            "users_total": users,
            "recent_companies": recent,
        }

    def list_companies(self, *, query: str, status: str) -> list[tuple[Company, int]]:
        user_count = (
            select(func.count(User.id))
            .where(User.company_id == Company.id)
            .correlate(Company)
            .scalar_subquery()
            .label("users_count")
        )
        statement = select(Company, user_count)
        normalized = query.strip()
        if normalized:
            pattern = f"%{normalized}%"
            statement = statement.where(
                or_(
                    Company.name.ilike(pattern),
                    Company.short_name.ilike(pattern),
                    Company.prefix.ilike(pattern),
                    Company.nip.ilike(pattern),
                    Company.email.ilike(pattern),
                    Company.city.ilike(pattern),
                )
            )
        if status == "active":
            statement = statement.where(Company.is_active.is_(True))
        elif status == "inactive":
            statement = statement.where(Company.is_active.is_(False))
        statement = statement.order_by(Company.name.asc(), Company.id.asc())
        return [(row[0], int(row[1] or 0)) for row in db.session.execute(statement).all()]

    def get_company(self, company_id: int) -> Company | None:
        return db.session.get(Company, company_id)

    def list_company_users(self, company_id: int) -> list[User]:
        return list(
            db.session.scalars(
                select(User)
                .where(User.company_id == company_id)
                .order_by(User.login.asc(), User.id.asc())
            ).all()
        )

    def save_company(self, *, company: Company | None, data: dict[str, Any]) -> Company:
        is_new = company is None
        prefix = str(data["prefix"]).strip().upper()
        nip = str(data.get("nip") or "").strip() or None
        duplicate_prefix_query = select(Company.id).where(func.upper(Company.prefix) == prefix)
        if company is not None:
            duplicate_prefix_query = duplicate_prefix_query.where(Company.id != company.id)
        duplicate_prefix = db.session.scalar(duplicate_prefix_query.limit(1))
        if duplicate_prefix is not None:
            raise ValueError("Podany prefix firmy jest już używany.")
        duplicate_nip = None
        if nip:
            duplicate_nip_query = select(Company.id).where(Company.nip == nip)
            if company is not None:
                duplicate_nip_query = duplicate_nip_query.where(Company.id != company.id)
            duplicate_nip = db.session.scalar(duplicate_nip_query.limit(1))
        if duplicate_nip is not None:
            raise ValueError("Podany NIP jest już używany.")
        if company is None:
            company = Company()
            db.session.add(company)
        company.name = str(data["name"]).strip()
        company.short_name = str(data.get("short_name") or "").strip() or None
        company.prefix = str(data["prefix"]).strip().upper()
        company.nip = str(data.get("nip") or "").strip() or None
        company.address = str(data.get("address") or "").strip() or None
        company.postal_code = str(data.get("postal_code") or "").strip() or None
        company.city = str(data.get("city") or "").strip() or None
        company.email = str(data.get("email") or "").strip() or None
        company.phone = str(data.get("phone") or "").strip() or None
        company.is_active = bool(data.get("is_active"))
        company.updated_by = current_user.id
        if is_new:
            company.created_by = current_user.id
        db.session.flush()
        record_audit_event(
            action="PLATFORM_COMPANY_CREATED" if is_new else "PLATFORM_COMPANY_UPDATED",
            actor=current_user,
            company_id=None,
            object_type="Company",
            object_id=company.id,
            description="Utworzono firmę." if is_new else "Zmieniono dane firmy.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        return company

    def toggle_company(self, company: Company) -> bool:
        company.is_active = not company.is_active
        company.updated_by = current_user.id
        action = (
            "PLATFORM_COMPANY_ACTIVATED" if company.is_active else "PLATFORM_COMPANY_DEACTIVATED"
        )
        record_audit_event(
            action=action,
            actor=current_user,
            company_id=None,
            object_type="Company",
            object_id=company.id,
            description="Aktywowano firmę." if company.is_active else "Dezaktywowano firmę.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        return company.is_active


platform_company_service = PlatformCompanyService()
