"""Unit tests for secure database configuration and SQL construction."""

import pytest

from multi_agent_ai_data_analyst.database.config import DatabaseSettings


def test_reads_reader_credentials_and_local_defaults() -> None:
    settings = DatabaseSettings.from_environment(
        {
            "POSTGRES_DB": "analyst_db",
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "admin-secret",
            "ANALYTICS_READER_PASSWORD": "reader-secret",
        }
    )

    assert settings.host == "127.0.0.1"
    assert settings.port == 54329
    assert settings.username == "analytics_reader"
    assert settings.password == "reader-secret"
    assert "reader-secret" not in repr(settings)

    rendered = settings.url().render_as_string(hide_password=False)
    assert "reader-secret" in rendered


def test_process_environment_overrides_env_file(monkeypatch) -> None:
    monkeypatch.setenv("POSTGRES_DB", "environment_db")
    monkeypatch.setenv("ANALYTICS_READER_PASSWORD", "environment-secret")

    settings = DatabaseSettings.from_environment()

    assert settings.database == "environment_db"
    assert settings.password == "environment-secret"


def test_never_uses_admin_postgres_credentials() -> None:
    settings = DatabaseSettings.from_environment(
        {
            "POSTGRES_DB": "analyst_db",
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "admin-secret",
            "ANALYTICS_READER_PASSWORD": "reader-secret",
        }
    )

    assert settings.username == "analytics_reader"
    assert settings.password != "admin-secret"


def test_missing_required_settings_names_only_missing_variables() -> None:
    with pytest.raises(ValueError, match="ANALYTICS_READER_PASSWORD"):
        DatabaseSettings.from_environment({"POSTGRES_DB": "analyst_db"})


def test_invalid_and_out_of_range_ports_are_rejected() -> None:
    base = {
        "POSTGRES_DB": "analyst_db",
        "ANALYTICS_READER_PASSWORD": "reader-secret",
    }

    with pytest.raises(ValueError, match="integer"):
        DatabaseSettings.from_environment(
            {
                **base,
                "DATABASE_PORT": "invalid",
            }
        )

    with pytest.raises(ValueError, match="between 1 and 65535"):
        DatabaseSettings.from_environment(
            {
                **base,
                "DATABASE_PORT": "70000",
            }
        )


def test_application_rejects_administrator_identity() -> None:
    with pytest.raises(ValueError, match="analytics_reader"):
        DatabaseSettings.from_environment(
            {
                "POSTGRES_DB": "analyst_db",
                "ANALYTICS_READER_PASSWORD": "reader-secret",
                "ANALYTICS_READER_USER": "postgres",
            }
        )
