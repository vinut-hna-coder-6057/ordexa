"""Cross-process fixed-window limiting for evaluation-token issuance."""
from __future__ import annotations

import hmac
import os
import time

from sqlalchemy import case, select, text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import EvaluationTokenRateLimit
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


def _mysql_quota_upsert(key_hash: str, bucket: int):
    statement = mysql_insert(EvaluationTokenRateLimit).values(
        key_hash=key_hash,
        window_start=bucket,
        request_count=1,
    )
    return statement.on_duplicate_key_update(
        [
            (
                "request_count",
                case(
                    (
                        EvaluationTokenRateLimit.window_start == statement.inserted.window_start,
                        EvaluationTokenRateLimit.request_count + 1,
                    ),
                    else_=1,
                ),
            ),
            ("window_start", statement.inserted.window_start),
        ]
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

    Only a SHA-256 digest is persisted. Dialect-specific atomic UPSERTs
    serialize concurrent writers across processes; no Python-local state is used.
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
        dialect = db.get_bind().dialect.name
        if dialect == "sqlite":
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
        elif dialect == "mysql":
            db.execute(_mysql_quota_upsert(key_hash, bucket))
            # The upsert holds its row lock until commit, so this read sees the
            # count created by this request before another worker can advance it.
            count = db.execute(
                select(EvaluationTokenRateLimit.request_count).where(
                    EvaluationTokenRateLimit.key_hash == key_hash
                )
            ).scalar_one()
        else:
            raise RuntimeError("Evaluation token limiting is unsupported for this database.")
        # Persist quota consumption before the endpoint creates a user. An
        # allowed counter is therefore retained even if token creation fails.
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    return count <= limit
