from __future__ import annotations

import importlib.util
from pathlib import Path

from app.rbac.permissions import PERMISSION_CODES

PATH = (
    Path(__file__).parents[1]
    / "migrations"
    / "versions"
    / "a2c3d4e5f6b7_add_user_permissions_and_rbac_catalog.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("rbac_migration", PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_rbac_migration_is_next_head_and_catalog_matches_application():
    migration = _load()
    assert migration.down_revision == "91c2d4e7f6a8"
    assert set(migration.PERMISSIONS) == PERMISSION_CODES


def test_rbac_migration_preserves_data_and_guards_downgrade():
    source = PATH.read_text(encoding="utf-8")
    assert "user_permissions" in source and "op.create_table" in source
    assert "uq_user_permissions_scope" in source
    assert "INSERT INTO permissions" in source
    assert "INSERT INTO role_permissions" in source
    assert "DROP TABLE" not in source.upper()
    assert "DELETE FROM" not in source.upper()
    assert "Nie można usunąć tabeli user_permissions" in source
    assert "LEGACY_ROLE_PERMISSION_MAP" in source
    assert "WHERE NOT EXISTS" in source
