"""Secure configuration for analytics-reader database connections."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    host: str
    port: int
    database: str
    username: str
    password: str = field(repr=False)

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> "DatabaseSettings":
        if environ is None:
            load_dotenv(PROJECT_ROOT / ".env", override=False)
            values: Mapping[str, str] = os.environ
        else:
            values = environ

        required = ("POSTGRES_DB", "ANALYTICS_READER_PASSWORD")
        missing = [name for name in required if not values.get(name, "").strip()]

        if missing:
            raise ValueError("Missing required settings: " + ", ".join(missing))

        try:
            port = int(values.get("DATABASE_PORT", "54329"))
        except ValueError as exc:
            raise ValueError("DATABASE_PORT must be an integer.") from exc

        if not 1 <= port <= 65535:
            raise ValueError("DATABASE_PORT must be between 1 and 65535.")

        host = values.get("DATABASE_HOST", "127.0.0.1").strip()
        username = values.get("ANALYTICS_READER_USER", "analytics_reader").strip()

        if not host:
            raise ValueError("DATABASE_HOST must not be empty.")

        if username != "analytics_reader":
            raise ValueError("Application connections must use analytics_reader.")

        return cls(
            host=host,
            port=port,
            database=values["POSTGRES_DB"].strip(),
            username=username,
            password=values["ANALYTICS_READER_PASSWORD"],
        )

    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.username,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.database,
        )
