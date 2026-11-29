"""Bounded SQLAlchemy connection pool with read-only session defaults."""

from sqlalchemy import Engine, create_engine

from multi_agent_ai_data_analyst.database.config import DatabaseSettings


def create_database_engine(settings: DatabaseSettings) -> Engine:
    options = (
        "-c default_transaction_read_only=on "
        "-c statement_timeout=15000 "
        "-c lock_timeout=3000"
    )

    return create_engine(
        settings.url(),
        pool_size=2,
        max_overflow=0,
        pool_timeout=10,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_reset_on_return="rollback",
        hide_parameters=True,
        connect_args={"options": options},
    )
