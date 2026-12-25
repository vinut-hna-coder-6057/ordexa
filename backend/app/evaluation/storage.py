"""Strict storage and endpoint validation for isolated evaluation runs."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy.engine import make_url


BACKEND_DIR = Path(__file__).resolve().parents[2]
EVALUATION_DATA_DIR = BACKEND_DIR / "data" / "evaluation"
EVALUATION_DATABASE_NAME = "ordexa_eval.sqlite3"
EVALUATION_CHECKPOINT_NAME = "ordexa_eval_checkpoints.sqlite3"
CHECKPOINT_ENV_NAME = "ORDEXA_CHECKPOINT_DB_PATH"
EVALUATION_MODE_ENV_NAME = "ORDEXA_EVALUATION_MODE"


def evaluation_mode_enabled(value: str | None = None) -> bool:
    value = os.getenv(EVALUATION_MODE_ENV_NAME) if value is None else value
    return str(value or "").strip().casefold() in {"1", "true", "yes", "on"}


def expected_evaluation_database(data_dir: str | Path = EVALUATION_DATA_DIR) -> Path:
    return Path(data_dir).resolve() / EVALUATION_DATABASE_NAME


def expected_evaluation_checkpoint(data_dir: str | Path = EVALUATION_DATA_DIR) -> Path:
    return Path(data_dir).resolve() / EVALUATION_CHECKPOINT_NAME


def resolve_database_url(
    configured_url: str | None,
    default_url: str,
    *,
    evaluation_mode: bool,
    data_dir: str | Path = EVALUATION_DATA_DIR,
) -> str:
    if not evaluation_mode:
        return configured_url or default_url
    if not configured_url:
        raise RuntimeError(
            "Evaluation mode requires an explicit ORDEXA_DATABASE_URL; refusing the normal database default."
        )
    try:
        parsed = make_url(configured_url)
    except Exception as error:
        raise RuntimeError("Evaluation ORDEXA_DATABASE_URL is invalid.") from error
    if parsed.get_backend_name() != "sqlite" or not parsed.database:
        raise RuntimeError("Evaluation mode requires a file-backed SQLite database URL.")
    database_path = Path(parsed.database)
    if not database_path.is_absolute():
        raise RuntimeError("Evaluation database path must be absolute.")
    if database_path.resolve() != expected_evaluation_database(data_dir):
        raise RuntimeError(
            "Evaluation ORDEXA_DATABASE_URL must target the dedicated ordexa_eval.sqlite3 file."
        )
    normal_database = BACKEND_DIR / "data" / "ordexa_commerce.sqlite3"
    if database_path.exists() and normal_database.exists():
        try:
            if database_path.samefile(normal_database):
                raise RuntimeError("Evaluation database must not alias the normal Commerce database.")
        except OSError as error:
            raise RuntimeError("Could not verify evaluation database file identity.") from error
    return configured_url


def resolve_checkpoint_path(
    configured_path: str | Path | None,
    normal_default: str | Path,
    *,
    evaluation_mode: bool,
    data_dir: str | Path = EVALUATION_DATA_DIR,
) -> Path:
    if evaluation_mode and not configured_path:
        raise RuntimeError(
            f"Evaluation mode requires an explicit {CHECKPOINT_ENV_NAME}."
        )
    selected = Path(configured_path) if configured_path else Path(normal_default)
    if not selected.is_absolute():
        raise RuntimeError("Agent checkpoint path must be absolute.")
    resolved = selected.resolve()
    if evaluation_mode and resolved != expected_evaluation_checkpoint(data_dir):
        raise RuntimeError(
            f"Evaluation checkpoint must target the dedicated {EVALUATION_CHECKPOINT_NAME} file."
        )
    normal_path = Path(normal_default).resolve()
    if evaluation_mode and resolved.exists() and normal_path.exists():
        try:
            if resolved.samefile(normal_path):
                raise RuntimeError("Evaluation checkpoint must not alias normal Agent checkpoint storage.")
        except OSError as error:
            raise RuntimeError("Could not verify evaluation checkpoint file identity.") from error
    return resolved


def validate_evaluation_api_base_url(value: str | None) -> str:
    if not value:
        raise RuntimeError(
            "Evaluation mode requires ORDEXA_API_BASE_URL for the isolated Commerce API."
        )
    parsed = urlsplit(value)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.port != 8102
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "Evaluation ORDEXA_API_BASE_URL must be the loopback Commerce API on port 8102."
        )
    return value.rstrip("/")


def validate_evaluation_runner_urls(agent_api: str, commerce_api: str) -> None:
    expected = ((agent_api, 8103, "Agent"), (commerce_api, 8102, "Commerce"))
    for value, port, label in expected:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost"}
            or parsed.port != port
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                f"Evaluation {label} URL must target its dedicated loopback port {port}."
            )


def validate_evaluation_runner_environment(
    agent_api: str,
    commerce_api: str,
    *,
    data_dir: str | Path = EVALUATION_DATA_DIR,
) -> None:
    if not evaluation_mode_enabled():
        raise ValueError("Integration evaluation requires ORDEXA_EVALUATION_MODE=true.")
    try:
        resolve_database_url(
            os.getenv("ORDEXA_DATABASE_URL"),
            "",
            evaluation_mode=True,
            data_dir=data_dir,
        )
        resolve_checkpoint_path(
            os.getenv(CHECKPOINT_ENV_NAME),
            BACKEND_DIR / "data" / "ordexa_checkpoints.sqlite3",
            evaluation_mode=True,
            data_dir=data_dir,
        )
        validate_evaluation_api_base_url(os.getenv("ORDEXA_API_BASE_URL"))
    except RuntimeError as error:
        raise ValueError(str(error)) from error
    validate_evaluation_runner_urls(agent_api, commerce_api)


def evaluation_cleanup_targets(
    data_dir: str | Path,
    database_path: str | Path,
    checkpoint_path: str | Path,
) -> list[Path]:
    """Return only known SQLite artifacts directly inside the dedicated dir."""
    directory = Path(data_dir).resolve()
    expected = {
        expected_evaluation_database(directory),
        expected_evaluation_checkpoint(directory),
    }
    supplied = {Path(database_path).resolve(), Path(checkpoint_path).resolve()}
    if supplied != expected:
        raise ValueError("Cleanup paths do not exactly match the dedicated evaluation files.")
    targets = []
    for database in sorted(expected, key=lambda path: path.name):
        for suffix in ("", "-wal", "-shm", "-journal"):
            target = Path(f"{database}{suffix}")
            if target.parent.resolve() != directory or target.name not in {
                f"{database.name}{suffix}"
            }:
                raise ValueError("Cleanup target escaped the evaluation directory.")
            targets.append(target)
    return targets
