from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from collections import deque
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials

PROJECT_ROOT = __file__
for parent in __import__("pathlib").Path(PROJECT_ROOT).parents:
    if (parent / "pyproject.toml").is_file():
        load_dotenv(parent / ".env", override=False)
        break

basic_scheme = HTTPBasic(auto_error=False, realm="Mosaic Analyst")
LOGIN_WINDOW_SECONDS = 900
MAX_FAILED_ATTEMPTS = 5
MIN_PBKDF2_ITERATIONS = 100_000
MAX_PBKDF2_ITERATIONS = 1_000_000


def authentication_required() -> bool:
    return os.getenv("APP_AUTH_REQUIRED", "false").strip().casefold() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _password_parameters() -> tuple[int, bytes, bytes]:
    parts = os.getenv("APP_PASSWORD_HASH", "").split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        raise ValueError("Invalid APP_PASSWORD_HASH format.")
    iterations = int(parts[1])
    if not MIN_PBKDF2_ITERATIONS <= iterations <= MAX_PBKDF2_ITERATIONS:
        raise ValueError("Unsupported password hash iteration count.")
    salt = _decode(parts[2])
    digest = _decode(parts[3])
    if len(salt) < 16 or len(digest) != hashlib.sha256().digest_size:
        raise ValueError("Invalid password hash salt or digest.")
    return iterations, salt, digest


def validate_auth_configuration() -> None:
    production = os.getenv("APP_ENV", "development").casefold() == "production"
    enabled = authentication_required()
    if production and not enabled:
        raise RuntimeError("Production requires APP_AUTH_REQUIRED=true.")
    if not enabled:
        return
    if len(os.getenv("APP_AUTH_USERNAME", "")) < 3:
        raise RuntimeError("APP_AUTH_USERNAME must contain at least 3 characters.")
    try:
        _password_parameters()
    except (ValueError, TypeError) as exc:
        raise RuntimeError("APP_PASSWORD_HASH is missing or invalid.") from exc


async def require_auth(
    request: Request,
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic_scheme)],
) -> None:
    if not authentication_required():
        return
    if credentials is None or len(credentials.password) > 1024:
        raise HTTPException(status_code=401, detail="Authentication required.")
    state = request.app.state
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()

    async with state.auth_lock:
        recent = deque(
            stamp
            for stamp in state.auth_attempts.get(address, deque())
            if now - stamp < LOGIN_WINDOW_SECONDS
        )
        state.auth_attempts[address] = recent
        if len(recent) >= MAX_FAILED_ATTEMPTS:
            raise HTTPException(
                status_code=429,
                detail="Too many failed authentication attempts. Try again later.",
                headers={"Retry-After": str(LOGIN_WINDOW_SECONDS)},
            )

    iterations, salt, expected = _password_parameters()
    actual = hashlib.pbkdf2_hmac(
        "sha256", credentials.password.encode("utf-8"), salt, iterations
    )
    expected_user = os.environ["APP_AUTH_USERNAME"]
    valid_user = hmac.compare_digest(
        credentials.username.encode("utf-8"), expected_user.encode("utf-8")
    )
    valid_password = hmac.compare_digest(actual, expected)

    if not valid_user or not valid_password:
        async with state.auth_lock:
            state.auth_attempts.setdefault(address, deque()).append(now)
        raise HTTPException(status_code=401, detail="Credentials not accepted.")

    async with state.auth_lock:
        state.auth_attempts.pop(address, None)
