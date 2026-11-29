"""Static checks for the least-privilege PostgreSQL role bootstrap."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLE_SQL = ROOT / "database" / "sql" / "002_create_analytics_reader.psql"


def test_reader_role_has_only_explicit_read_grants() -> None:
    sql = ROLE_SQL.read_text(encoding="utf-8")
    assert "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION" in sql
    assert "GRANT CONNECT ON DATABASE analyst_db TO analytics_reader" in sql
    assert "GRANT USAGE ON SCHEMA business, analytics TO analytics_reader" in sql
    expected_grant = (
        "GRANT SELECT ON ALL TABLES IN SCHEMA business, analytics TO analytics_reader"
    )
    assert expected_grant in sql


def test_reader_role_revokes_public_temporary_table_privilege() -> None:
    sql = ROLE_SQL.read_text(encoding="utf-8")
    assert "REVOKE TEMPORARY ON DATABASE analyst_db FROM PUBLIC" in sql
    assert "REVOKE CREATE ON SCHEMA public FROM PUBLIC" in sql


def test_reader_role_uses_restricted_defaults() -> None:
    sql = ROLE_SQL.read_text(encoding="utf-8")
    assert "ALTER ROLE analytics_reader SET default_transaction_read_only = on" in sql
    assert "ALTER ROLE analytics_reader SET statement_timeout = '30s'" in sql
    assert "ALTER ROLE analytics_reader SET lock_timeout = '2s'" in sql
    expected_path = (
        "ALTER ROLE analytics_reader SET search_path = business, analytics, pg_catalog"
    )
    assert expected_path in sql


def test_reader_password_is_supplied_outside_the_sql_file() -> None:
    sql = ROLE_SQL.read_text(encoding="utf-8")
    assert "\\getenv reader_password ANALYTICS_READER_PASSWORD" in sql
    assert ":'reader_password'" in sql
    assert "PASSWORD '" not in sql


def test_verification_script_does_not_force_overwrite_seed_output() -> None:
    script_path = ROOT / "scripts" / "verify_database_foundation.sh"
    script = script_path.read_text(encoding="utf-8")
    assert "--force" not in script
    assert "refusing to overwrite" in script


def test_schema_wrapper_refuses_to_reapply_to_nonempty_business_schema() -> None:
    script = (ROOT / "scripts" / "apply_database_schema.sh").read_text(encoding="utf-8")
    assert "information_schema.tables" in script
    assert "Refusing to reapply initial schema DDL" in script
    assert "ON_ERROR_STOP=1" in script


def test_database_scripts_never_remove_persistent_volumes() -> None:
    scripts = ROOT / "scripts"
    for path in scripts.glob("*.sh"):
        content = path.read_text(encoding="utf-8")
        assert "docker compose down -v" not in content
        assert "docker volume rm" not in content


def test_seed_loader_does_not_truncate_or_delete_business_data() -> None:
    loader = (ROOT / "database" / "seed" / "load_seed.psql").read_text(encoding="utf-8")
    executable_lines = "\n".join(
        line for line in loader.splitlines() if not line.lstrip().startswith("--")
    ).upper()
    assert "TRUNCATE" not in executable_lines
    assert "DELETE FROM" not in executable_lines


def test_permission_script_covers_denied_operations() -> None:
    script_path = ROOT / "scripts" / "test_analytics_reader_permissions.sh"
    script = script_path.read_text(encoding="utf-8")
    for operation in (
        '"INSERT"',
        '"UPDATE"',
        '"DELETE"',
        '"TRUNCATE"',
        '"CREATE TABLE"',
        '"ALTER TABLE"',
        '"DROP TABLE"',
        '"CREATE SCHEMA"',
        '"CREATE TEMP TABLE"',
        '"SET ROLE analyst_admin"',
    ):
        assert operation in script
    assert "SET default_transaction_read_only = off" in script


def test_post_load_integrity_validation_is_read_only() -> None:
    sql_path = ROOT / "database" / "sql" / "003_verify_seed_integrity.sql"
    script_path = ROOT / "scripts" / "verify_seed_integrity.sh"
    sql = sql_path.read_text(encoding="utf-8")
    script = script_path.read_text(encoding="utf-8")
    assert "BEGIN READ ONLY;" in sql
    assert "COMMIT;" in sql
    assert "RAISE EXCEPTION" in sql
    assert "SUM(re.quantity_received) > oi.quantity" in sql
    assert (
        "SUM(re.refund_amount) > (oi.quantity * oi.unit_price - oi.discount_amount)"
        in sql
    )
    assert "business.marketing_campaigns" in sql
    assert "return request(s) predate their order" in sql
    assert "003_verify_seed_integrity.sql" in script
    assert "docker compose down -v" not in script


def test_reader_role_refuses_to_reuse_an_existing_unverified_role() -> None:
    sql = ROLE_SQL.read_text(encoding="utf-8")
    assert (
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analytics_reader')" in sql
    )
    assert "Refusing to reuse an unverified role" in sql
    assert "NOBYPASSRLS" in sql
