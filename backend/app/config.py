"""Shared environment loading for the local Ordexa services."""

import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROOT_ENV_FILE = PROJECT_ROOT / ".env"
ENVIRONMENT_ENV_NAME = "ORDEXA_ENVIRONMENT"
LOCAL_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
)


def load_environment(env_file: str | Path | None = None) -> bool:
    """Load the repository root .env without overriding process variables.

    Production deployments can omit the file and provide configuration through
    the process environment. No defaults or generated secrets are introduced.
    """
    path = Path(env_file) if env_file is not None else ROOT_ENV_FILE
    return load_dotenv(dotenv_path=path, override=False)


def production_mode(value: str | None = None) -> bool:
    """Whether strict deployment configuration is required."""
    selected = os.getenv(ENVIRONMENT_ENV_NAME) if value is None else value
    return str(selected or "").strip().casefold() in {"production", "prod"}


def _is_temporary_path(path: Path) -> bool:
    resolved = path.resolve()
    candidates = {Path(tempfile.gettempdir()).resolve()}
    for variable in ("TMP", "TEMP", "TMPDIR"):
        value = os.getenv(variable)
        if value:
            candidates.add(Path(value).resolve())
    for candidate in candidates:
        try:
            resolved.relative_to(candidate)
            return True
        except ValueError:
            pass
    return False


def validate_production_database_url(value: str | None) -> str:
    """Require a persistent, absolute, file-backed SQLite Commerce URL."""
    from sqlalchemy.engine import make_url

    if not value:
        raise RuntimeError("Production requires ORDEXA_DATABASE_URL.")
    try:
        parsed = make_url(value)
    except Exception as error:
        raise RuntimeError("Production ORDEXA_DATABASE_URL is invalid.") from error
    database = parsed.database
    if (
        parsed.get_backend_name() != "sqlite"
        or not database
        or database == ":memory:"
        or parsed.query.get("mode") == "memory"
    ):
        raise RuntimeError("Production ORDEXA_DATABASE_URL must use file-backed SQLite.")
    path = Path(database)
    if not path.is_absolute() or _is_temporary_path(path):
        raise RuntimeError(
            "Production ORDEXA_DATABASE_URL must use an absolute path on persistent storage."
        )
    return value


def validate_production_checkpoint_path(
    value: str | Path | None,
    commerce_database_url: str | None = None,
) -> Path:
    """Require durable file-backed LangGraph storage in production."""
    if not value:
        raise RuntimeError("Production requires ORDEXA_CHECKPOINT_DB_PATH.")
    path = Path(value)
    if not path.is_absolute() or _is_temporary_path(path):
        raise RuntimeError(
            "Production ORDEXA_CHECKPOINT_DB_PATH must be an absolute path on persistent storage."
        )
    resolved = path.resolve()
    if commerce_database_url:
        from sqlalchemy.engine import make_url

        commerce_path = Path(make_url(commerce_database_url).database or "").resolve()
        if resolved == commerce_path:
            raise RuntimeError(
                "Production Agent checkpoint storage must be separate from the Commerce database."
            )
    return resolved


def initialize_sqlite_parent(database_url: str) -> None:
    """Create the parent directory for a file-backed SQLite database."""
    from sqlalchemy.engine import make_url

    parsed = make_url(database_url)
    if parsed.get_backend_name() != "sqlite" or not parsed.database or parsed.database == ":memory:":
        return
    path = Path(parsed.database)
    path.parent.mkdir(parents=True, exist_ok=True)


def cors_origins(value: str | None = None) -> list[str]:
    """Return exact browser origins; never permit wildcard CORS credentials."""
    load_environment()
    if value is None:
        import os

        value = os.getenv("ORDEXA_CORS_ORIGINS")
    if not value or not value.strip():
        return list(LOCAL_CORS_ORIGINS)

    origins = []
    for candidate in value.split(","):
        origin = candidate.strip().rstrip("/")
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
            or "*" in origin
            or (
                parsed.scheme == "http"
                and parsed.hostname.casefold() not in {"localhost", "127.0.0.1", "::1"}
            )
        ):
            raise RuntimeError(
                "ORDEXA_CORS_ORIGINS must contain exact HTTPS origins; HTTP is allowed only for local development."
            )
        try:
            if parsed.port is not None and not 1 <= parsed.port <= 65535:
                raise ValueError
        except ValueError as error:
            raise RuntimeError("ORDEXA_CORS_ORIGINS contains an invalid port.") from error
        origins.append(origin)
    if not origins or len(set(origins)) != len(origins):
        raise RuntimeError("ORDEXA_CORS_ORIGINS must contain unique exact origins.")
    return origins
