"""Create a private local .env file with a generated PostgreSQL bootstrap password."""

from __future__ import annotations

import os
import secrets
from pathlib import Path


def main() -> int:
    env_path = Path(".env")

    admin_password = secrets.token_urlsafe(32)
    reader_password = secrets.token_urlsafe(32)
    content = (
        "POSTGRES_DB=analyst_db\n"
        "POSTGRES_USER=analyst_admin\n"
        f"POSTGRES_PASSWORD={admin_password}\n"
        f"ANALYTICS_READER_PASSWORD={reader_password}\n"
    )
    # O_EXCL prevents a race that could overwrite an existing secrets file.
    # The 0o600 mode is applied atomically when the file is created.
    try:
        file_descriptor = os.open(
            env_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
    except FileExistsError as exc:
        raise SystemExit(
            "Refusing to overwrite existing .env. Inspect it or back it up first."
        ) from exc

    with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)

    print("Created .env with a generated local PostgreSQL bootstrap password.")
    print(
        "The password was not printed. Keep .env private; it must never be committed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
