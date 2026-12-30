from __future__ import annotations

from typing import Any

from flask import request
from sqlalchemy import delete, func, or_, select
from werkzeug.security import generate_password_hash

from app.core.security import record_audit_event
from app.extensions import db
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.models.user_permission import UserPermission
from app.models.user_role import UserRole
from app.rbac.permissions import PERMISSION_CODES
from app.settings.access import has_company_admin_role


class CompanyUserError(Exception):
    pass


class CompanyUserService:
    def list_users(self, *, company_id: int, query: str = "") -> list[User]:
        statement = (
            select(User)
            .where(User.company_id == company_id)
            .order_by(User.login.asc(), User.id.asc())
        )
        text = query.strip()
        if text:
            pattern = f"%{text}%"
            statement = statement.where(
                or_(
                    User.login.ilike(pattern),
                    User.email.ilike(pattern),
                    User.first_name.ilike(pattern),
                    User.last_name.ilike(pattern),
                )
            )
        return list(db.session.scalars(statement).all())

    def get_user(self, *, user_id: int, company_id: int) -> User | None:
        return db.session.scalar(
            select(User).where(User.id == user_id, User.company_id == company_id)
        )

    def list_roles(self, *, company_id: int) -> list[Role]:
        return list(
            db.session.scalars(
                select(Role)
                .where(Role.company_id == company_id, Role.is_active.is_(True))
                .order_by(Role.name.asc(), Role.id.asc())
            ).all()
        )

    def list_permissions(self, *, company_id: int) -> list[Permission]:
        return list(
            db.session.scalars(
                select(Permission)
                .where(
                    Permission.company_id == company_id,
                    Permission.is_active.is_(True),
                    Permission.name.in_(PERMISSION_CODES),
                )
                .order_by(Permission.name.asc())
            ).all()
        )

    def user_role_ids(self, user: User, *, company_id: int) -> list[int]:
        return list(
            db.session.scalars(
                select(UserRole.role_id).where(
                    UserRole.user_id == user.id, UserRole.company_id == company_id
                )
            ).all()
        )

    def user_permission_codes(self, user: User, *, company_id: int) -> set[str]:
        return set(
            db.session.scalars(
                select(Permission.name)
                .join(UserPermission, UserPermission.permission_id == Permission.id)
                .where(UserPermission.user_id == user.id)
                .where(UserPermission.company_id == company_id, UserPermission.is_active.is_(True))
                .where(Permission.company_id == company_id, Permission.is_active.is_(True))
            ).all()
        )

    def create_user(self, *, actor: User, company_id: int, data: dict[str, Any]) -> int:
        login = str(data["login"]).strip()
        if db.session.scalar(select(User.id).where(User.login == login).limit(1)) is not None:
            raise CompanyUserError("Podany login jest już używany.")
        password = str(data.get("password") or "")
        if not password:
            raise CompanyUserError("Hasło jest wymagane przy tworzeniu użytkownika.")
        role = self._get_company_role(int(data["role_id"]), company_id)
        if role is None:
            raise CompanyUserError("Nieprawidłowa rola dla tej firmy.")
        user = User()
        user.login = login
        user.email = str(data.get("email") or "").strip() or None
        user.first_name = str(data.get("first_name") or "").strip() or None
        user.last_name = str(data.get("last_name") or "").strip() or None
        user.phone = str(data.get("phone") or "").strip() or None
        user.password_hash = generate_password_hash(password)
        user.company_id = company_id
        user.created_by = actor.id
        user.updated_by = actor.id
        db.session.add(user)
        db.session.flush()
        db.session.add(UserRole(user_id=user.id, role_id=role.id, company_id=company_id))
        self._replace_permissions(
            user=user,
            role=role,
            company_id=company_id,
            codes=list(data.get("permission_codes") or []),
        )
        record_audit_event(
            action="USER_CREATED",
            actor=actor,
            company_id=company_id,
            object_type="User",
            object_id=user.id,
            description="Utworzono użytkownika firmy.",
            ip_address=request.remote_addr,
        )
        record_audit_event(
            action="USER_ROLE_ASSIGNED",
            actor=actor,
            company_id=company_id,
            object_type="User",
            object_id=user.id,
            description=f"Przypisano rolę {role.name}.",
            ip_address=request.remote_addr,
        )
        selected_codes = set(data.get("permission_codes") or [])
        if selected_codes and role.name.strip().lower() not in {
            "administrator",
            "admin",
            "owner",
            "właściciel",
            "właściciel firmy",
        }:
            record_audit_event(
                action="USER_PERMISSIONS_GRANTED",
                actor=actor,
                company_id=company_id,
                object_type="User",
                object_id=user.id,
                description=f"Przyznano {len(selected_codes)} uprawnień.",
                ip_address=request.remote_addr,
            )
        created_id = user.id
        db.session.commit()
        return created_id

    def update_user(
        self, *, actor: User, user: User, company_id: int, data: dict[str, Any]
    ) -> User:
        role = self._get_company_role(int(data["role_id"]), company_id)
        if role is None:
            raise CompanyUserError("Nieprawidłowa rola dla tej firmy.")
        current_role_ids = self.user_role_ids(user, company_id=company_id)
        previous_permission_codes = self.user_permission_codes(user, company_id=company_id)
        selected_codes = list(data.get("permission_codes") or [])
        security_change = (
            set(current_role_ids) != {role.id} or set(selected_codes) != previous_permission_codes
        )
        if actor.id == user.id and security_change:
            raise CompanyUserError("Nie możesz samodzielnie zmienić swojej roli ani uprawnień.")
        if has_company_admin_role(user, company_id) and role.name.strip().lower() not in {
            "administrator",
            "admin",
            "owner",
            "właściciel",
            "właściciel firmy",
        }:
            self._assert_not_last_admin(user=user, company_id=company_id)

        login = str(data["login"]).strip()
        duplicate = db.session.scalar(
            select(User.id).where(User.login == login, User.id != user.id).limit(1)
        )
        if duplicate is not None:
            raise CompanyUserError("Podany login jest już używany.")
        user.login = login
        user.email = str(data.get("email") or "").strip() or None
        user.first_name = str(data.get("first_name") or "").strip() or None
        user.last_name = str(data.get("last_name") or "").strip() or None
        user.phone = str(data.get("phone") or "").strip() or None
        password = str(data.get("password") or "")
        if password:
            user.password_hash = generate_password_hash(password)
        user.updated_by = actor.id
        db.session.execute(
            delete(UserRole).where(UserRole.user_id == user.id, UserRole.company_id == company_id)
        )
        db.session.flush()
        db.session.add(UserRole(user_id=user.id, role_id=role.id, company_id=company_id))
        self._replace_permissions(user=user, role=role, company_id=company_id, codes=selected_codes)
        record_audit_event(
            action="USER_UPDATED",
            actor=actor,
            company_id=company_id,
            object_type="User",
            object_id=user.id,
            description="Zmieniono dane, rolę lub uprawnienia użytkownika.",
            ip_address=request.remote_addr,
        )
        if set(current_role_ids) != {role.id}:
            record_audit_event(
                action="USER_ROLE_CHANGED",
                actor=actor,
                company_id=company_id,
                object_type="User",
                object_id=user.id,
                description=f"Zmieniono rolę na {role.name}.",
                ip_address=request.remote_addr,
            )
        selected_set = set(selected_codes)
        if selected_set - previous_permission_codes:
            record_audit_event(
                action="USER_PERMISSIONS_GRANTED",
                actor=actor,
                company_id=company_id,
                object_type="User",
                object_id=user.id,
                description=f"Przyznano {len(selected_set - previous_permission_codes)} uprawnień.",
                ip_address=request.remote_addr,
            )
        if previous_permission_codes - selected_set:
            record_audit_event(
                action="USER_PERMISSIONS_REVOKED",
                actor=actor,
                company_id=company_id,
                object_type="User",
                object_id=user.id,
                description=f"Odebrano {len(previous_permission_codes - selected_set)} uprawnień.",
                ip_address=request.remote_addr,
            )
        db.session.commit()
        return user

    def toggle_user(self, *, actor: User, user: User, company_id: int) -> bool:
        if actor.id == user.id:
            raise CompanyUserError("Nie możesz dezaktywować własnego konta.")
        if user.is_active and has_company_admin_role(user, company_id):
            self._assert_not_last_admin(user=user, company_id=company_id)
        user.is_active = not user.is_active
        user.updated_by = actor.id
        record_audit_event(
            action="USER_ACTIVATED" if user.is_active else "USER_DEACTIVATED",
            actor=actor,
            company_id=company_id,
            object_type="User",
            object_id=user.id,
            description="Zmieniono status konta użytkownika.",
            ip_address=request.remote_addr,
        )
        db.session.commit()
        return user.is_active

    def _get_company_role(self, role_id: int, company_id: int) -> Role | None:
        role = db.session.scalar(
            select(Role).where(
                Role.id == role_id, Role.company_id == company_id, Role.is_active.is_(True)
            )
        )
        if role is None or role.name.strip().lower() == "super admin":
            return None
        return role

    def _replace_permissions(
        self, *, user: User, role: Role, company_id: int, codes: list[str]
    ) -> None:
        if has_company_admin_role(user, company_id) or role.name.strip().lower() in {
            "administrator",
            "admin",
            "owner",
            "właściciel",
            "właściciel firmy",
        }:
            codes = []
        selected = {code for code in codes if code in PERMISSION_CODES}
        if len(selected) != len(set(codes)):
            raise CompanyUserError("Nieprawidłowe kody uprawnień.")
        db.session.execute(
            delete(UserPermission).where(
                UserPermission.user_id == user.id, UserPermission.company_id == company_id
            )
        )
        permissions = db.session.scalars(
            select(Permission).where(
                Permission.company_id == company_id,
                Permission.name.in_(selected),
                Permission.is_active.is_(True),
            )
        ).all()
        if len({item.name for item in permissions}) != len(selected):
            raise CompanyUserError("Wybrane uprawnienia nie należą do tej firmy.")
        for permission in permissions:
            db.session.add(
                UserPermission(user_id=user.id, permission_id=permission.id, company_id=company_id)
            )

    def _assert_not_last_admin(self, *, user: User, company_id: int) -> None:
        role_names = {"administrator", "admin", "owner", "właściciel", "właściciel firmy"}
        admins = list(
            db.session.scalars(
                select(User)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(
                    User.company_id == company_id,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .where(
                    UserRole.company_id == company_id,
                    Role.company_id == company_id,
                    Role.is_active.is_(True),
                )
                .where(func.lower(Role.name).in_(role_names))
                .distinct()
                .with_for_update()
            ).all()
        )
        if len(admins) == 1 and admins[0].id == user.id:
            raise CompanyUserError(
                "Nie można usunąć ani dezaktywować ostatniego Administratora firmy."
            )


company_user_service = CompanyUserService()
