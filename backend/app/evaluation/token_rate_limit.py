"""Cross-process fixed-window limiting for evaluation-token issuance."""
from __future__ import annotations

import hmac
import os
import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.security import jwt_secret


DEFAULT_LIMIT = 60
DEFAULT_WINDOW_SECONDS = 60
LIMIT_ENV_NAME = "ORDEXA_EVAL_TOKEN_RATE_LIMIT"
WINDOW_ENV_NAME = "ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS"


def _positive_integer(value: str | None, default: int, name: str) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer.") from error
    if parsed < 1 or parsed > 100_000:
        raise ValueError(f"{name} must be between 1 and 100000.")
    return parsed


def rate_limit_settings(environ: dict[str, str] | None = None) -> tuple[int, int]:
    values = os.environ if environ is None else environ
    return (
        _positive_integer(values.get(LIMIT_ENV_NAME), DEFAULT_LIMIT, LIMIT_ENV_NAME),
        _positive_integer(values.get(WINDOW_ENV_NAME), DEFAULT_WINDOW_SECONDS, WINDOW_ENV_NAME),
    )


def consume_evaluation_token_quota(
    db: Session,
    client_key: str,
    *,
    limit: int,
    window_seconds: int,
    now: int | None = None,
) -> bool:
    """Atomically consume one quota slot in the shared Commerce database.

    Only a SHA-256 digest is persisted. SQLite's atomic UPSERT serializes
    concurrent writers across worker processes; no Python-local state is used.
    """
    if limit < 1 or window_seconds < 1:
        raise ValueError("Rate limit and window must be positive.")
    bucket = (int(time.time()) if now is None else int(now))
    bucket -= bucket % window_seconds
    key_hash = hmac.new(
        jwt_secret().encode("utf-8"),
        (client_key or "unknown").encode("utf-8"),
        digestmod="sha256",
    ).hexdigest()
    try:
        db.execute(
            text(
                "DELETE FROM evaluation_token_rate_limits "
                "WHERE window_start < :cutoff"
            ),
            {"cutoff": bucket - max(86_400, window_seconds * 2)},
        )
        count = db.execute(
            text(
                "INSERT INTO evaluation_token_rate_limits "
                "(key_hash, window_start, request_count) VALUES "
                "(:key_hash, :window_start, 1) "
                "ON CONFLICT(key_hash) DO UPDATE SET "
                "window_start = excluded.window_start, "
                "request_count = CASE "
                "WHEN evaluation_token_rate_limits.window_start = excluded.window_start "
                "THEN evaluation_token_rate_limits.request_count + 1 ELSE 1 END "
                "RETURNING request_count"
            ),
            {"key_hash": key_hash, "window_start": bucket},
        ).scalar_one()
        # Persist quota consumption before the endpoint creates a user. An
        # allowed counter is therefore retained even if token creation fails.
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    return count <= limit
