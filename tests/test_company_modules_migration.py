from pathlib import Path

PATH = Path(__file__).parents[1] / "migrations" / "versions" / "b3d4e5f6a7c8_add_company_modules.py"


def test_company_module_migration_is_safe_and_follows_rbac_head():
    source = PATH.read_text(encoding="utf-8")
    assert 'down_revision = "a2c3d4e5f6b7"' in source
    assert "company_modules" in source and "uq_company_modules_company_code" in source
    assert "ForeignKeyConstraint" in source
    assert "server_default=sa.false()" in source
    assert "UPDATE companies" not in source
    assert "DELETE FROM" not in source
    assert "Nie można usunąć company_modules" in source
