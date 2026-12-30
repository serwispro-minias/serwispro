from __future__ import annotations

import importlib.util
from pathlib import Path

MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "migrations"
    / "versions"
    / "91c2d4e7f6a8_add_platform_super_admin_scope.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("platform_super_admin_migration", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_platform_super_admin_migration_preserves_existing_scope_and_has_guarded_downgrade():
    migration = _load_migration()
    assert migration.down_revision == "8b3d0e5f2c91"
    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert 'alter_column("company_id", existing_type=sa.Integer(), nullable=True)' in source
    assert 'add_column(sa.Column("address"' in source
    assert 'add_column(sa.Column("postal_code"' in source
    assert 'add_column(sa.Column("city"' in source
    assert "Nie można cofnąć migracji" in source
    assert "DROP TABLE" not in source.upper()
    assert "DELETE FROM" not in source.upper()
