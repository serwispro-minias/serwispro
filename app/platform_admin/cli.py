from __future__ import annotations

import click
from flask import Flask
from sqlalchemy import func, select
from werkzeug.security import generate_password_hash

from app.core.security import SUPER_ADMIN_ROLE_NAME, is_super_admin, record_audit_event
from app.extensions import db
from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


def _global_super_admin_exists() -> bool:
    return (
        db.session.scalar(
            select(UserRole.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.company_id.is_(None))
            .where(func.lower(Role.name) == SUPER_ADMIN_ROLE_NAME.lower())
            .limit(1)
        )
        is not None
    )


def create_super_admin(
    *, login: str, password: str, email: str | None, first_name: str | None, last_name: str | None
) -> User | None:
    if _global_super_admin_exists():
        return None
    if db.session.scalar(select(User.id).where(User.login == login).limit(1)) is not None:
        raise click.ClickException("Podany login jest już używany.")

    role = db.session.scalar(
        select(Role)
        .where(Role.company_id.is_(None), func.lower(Role.name) == SUPER_ADMIN_ROLE_NAME.lower())
        .limit(1)
    )
    if role is None:
        role = Role(name=SUPER_ADMIN_ROLE_NAME, description="Globalny administrator platformy")
        role.company_id = None
        db.session.add(role)
        db.session.flush()

    user = User(
        login=login,
        email=email,
        password_hash=generate_password_hash(password),
        first_name=first_name,
        last_name=last_name,
        company_id=None,
        is_active=True,
    )
    db.session.add(user)
    db.session.flush()
    link = UserRole(user_id=user.id, role_id=role.id, company_id=None)
    db.session.add(link)
    db.session.flush()
    if not is_super_admin(user):
        raise click.ClickException("Nie udało się zweryfikować roli Super Admin.")
    record_audit_event(
        action="PLATFORM_SUPER_ADMIN_CREATED",
        actor=user,
        company_id=None,
        object_type="User",
        object_id=user.id,
        description="Utworzono pierwsze konto Super Admin.",
    )
    created_id = user.id
    db.session.commit()
    return db.session.get(User, created_id)


def register_super_admin_cli(app: Flask) -> None:
    @app.cli.command("create-super-admin")
    @click.option(
        "--login",
        default=None,
        help="Login konta platformowego; przy braku zostanie wyświetlony bezpieczny prompt.",
    )
    @click.option("--email", default=None)
    @click.option("--first-name", default=None)
    @click.option("--last-name", default=None)
    def create_super_admin_command(
        login: str | None, email: str | None, first_name: str | None, last_name: str | None
    ) -> None:
        """Create the first platform Super Admin after interactive credential prompts."""

        if _global_super_admin_exists():
            click.echo("Konto Super Admin już istnieje; nie utworzono kolejnego konta.")
            return
        login_value = (login or click.prompt("Login Super Admin", type=str)).strip()
        email_value = email or click.prompt("E-mail", default="", show_default=False, type=str)
        first_name_value = first_name or click.prompt(
            "Imię", default="", show_default=False, type=str
        )
        last_name_value = last_name or click.prompt(
            "Nazwisko", default="", show_default=False, type=str
        )
        password = click.prompt("Hasło", hide_input=True, confirmation_prompt=True, type=str)
        if len(password) < 12:
            raise click.ClickException("Hasło musi mieć co najmniej 12 znaków.")
        created = create_super_admin(
            login=login_value,
            password=password,
            email=email_value.strip() or None,
            first_name=first_name_value.strip() or None,
            last_name=last_name_value.strip() or None,
        )
        if created is None:
            click.echo("Konto Super Admin już istnieje; nie utworzono kolejnego konta.")
            return
        click.echo(f"Utworzono konto Super Admin: {created.login}")
