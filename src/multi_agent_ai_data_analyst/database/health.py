"""Database identity and read-only session health checks."""

from dataclasses import dataclass

from sqlalchemy import Engine, text


@dataclass(frozen=True, slots=True)
class DatabaseHealth:
    current_user: str
    current_database: str
    server_version: str
    default_transaction_read_only: bool
    transaction_read_only: bool


def check_database_health(engine: Engine) -> DatabaseHealth:
    query = text("""
        SELECT
            current_user AS current_user_name,
            current_database() AS current_database_name,
            current_setting('server_version') AS server_version,
            current_setting(
                'default_transaction_read_only'
            ) AS default_read_only,
            current_setting('transaction_read_only') AS transaction_read_only
    """)

    with engine.connect() as connection:
        row = connection.execute(query).mappings().one()

    return DatabaseHealth(
        current_user=row["current_user_name"],
        current_database=row["current_database_name"],
        server_version=row["server_version"],
        default_transaction_read_only=row["default_read_only"] == "on",
        transaction_read_only=row["transaction_read_only"] == "on",
    )
