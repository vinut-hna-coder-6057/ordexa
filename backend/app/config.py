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


def cancellation_confirmation_ttl_seconds(value: str | None = None) -> int:
    """Return the validated server-side cancellation confirmation TTL."""
    raw = os.getenv("CANCELLATION_CONFIRMATION_TTL_SECONDS") if value is None else value
    try:
        ttl = int(str(raw or "300").strip())
    except (TypeError, ValueError) as error:
        raise RuntimeError(
            "CANCELLATION_CONFIRMATION_TTL_SECONDS must be a positive integer."
        ) from error
    if not 1 <= ttl <= 3600:
        raise RuntimeError(
            "CANCELLATION_CONFIRMATION_TTL_SECONDS must be between 1 and 3600 seconds."
        )
    return ttl


def order_simulator_enabled(
    value: str | None = None, environment: str | None = None
) -> bool:
    """Enable only by explicit opt-in outside production; prod always disables it."""
    setting = os.getenv("ORDER_SIMULATOR_ENABLED") if value is None else value
    environment_setting = (
        os.getenv(ENVIRONMENT_ENV_NAME) if environment is None else environment
    )
    if production_mode(environment_setting):
        return False
    return str(setting or "").strip().casefold() == "true"


def order_simulator_user_ids(value: str | None = None) -> set[str]:
    """Return server-configured user IDs permitted to use the demo simulator."""
    setting = os.getenv("ORDER_SIMULATOR_USER_IDS") if value is None else value
    return {
        candidate.strip()
        for candidate in str(setting or "").split(",")
        if candidate.strip()
    }


def order_simulator_authorized(user_id: str) -> bool:
    """Check feature availability and membership in the server-side allowlist."""
    return (
        order_simulator_enabled()
        and bool(user_id)
        and user_id in order_simulator_user_ids()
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
    """Validate durable production DB URLs and require verified MySQL TLS."""
    from sqlalchemy.engine import make_url

    if not value:
        raise RuntimeError("Production requires ORDEXA_DATABASE_URL.")
    try:
        normalized = normalize_database_url(value)
        parsed = make_url(normalized)
    except Exception as error:
        raise RuntimeError("Production ORDEXA_DATABASE_URL is invalid.") from error
    if parsed.get_backend_name() == "sqlite":
        database = parsed.database
        if (
            not database
            or database == ":memory:"
            or parsed.query.get("mode") == "memory"
        ):
            raise RuntimeError("Production SQLite requires a file-backed database.")
        path = Path(database)
        if not path.is_absolute() or _is_temporary_path(path):
            raise RuntimeError(
                "Production SQLite must use an absolute path on persistent storage."
            )
        return normalized

    if parsed.get_backend_name() == "mysql" and parsed.drivername == "mysql+pymysql":
        if not parsed.host or not parsed.database or not parsed.username or not parsed.password:
            raise RuntimeError(
                "Production MySQL URL must include a host, database, username, and password."
            )
        validate_mysql_ca_certificate(os.getenv("ORDEXA_MYSQL_CA_CERT"))
        return normalized

    raise RuntimeError(
        "Production ORDEXA_DATABASE_URL must use persistent SQLite or MySQL with PyMySQL."
    )


def normalize_database_url(value: str) -> str:
    """Use PyMySQL and remove only verified TLS URL hints.

    MySQL-compatible provider URLs may carry ``ssl-mode``. TLS is always
    configured by the CA path environment variable and verified in
    ``database_connect_args``.
    """
    from sqlalchemy.engine import make_url

    parsed = make_url(value)
    if parsed.get_backend_name() != "mysql":
        return value
    if parsed.drivername not in {"mysql", "mysql+pymysql"}:
        raise RuntimeError("MySQL database URLs must use the PyMySQL driver.")

    query = dict(parsed.query)
    ssl_mode = query.pop("ssl-mode", query.pop("ssl_mode", None))
    if ssl_mode is not None:
        if str(ssl_mode).upper() not in {"REQUIRED", "VERIFY_CA", "VERIFY_IDENTITY"}:
            raise RuntimeError("MySQL SSL mode must require certificate-verified TLS.")
    for option in ("ssl_disabled", "ssl_verify_cert", "ssl_verify_identity"):
        if option in query:
            raw = str(query.pop(option)).strip().casefold()
            if raw in {"1", "true", "yes", "on"} and option == "ssl_disabled":
                raise RuntimeError("MySQL TLS cannot be disabled.")
            if raw in {"0", "false", "no", "off"} and option != "ssl_disabled":
                raise RuntimeError("MySQL certificate verification cannot be disabled.")
    if any(key in query for key in ("ssl_ca", "ssl_cert", "ssl_key")):
        raise RuntimeError("Configure MySQL TLS certificates through environment settings.")

    return parsed.set(
        drivername="mysql+pymysql",
        query=query,
    ).render_as_string(hide_password=False)


def normalize_commerce_api_base_url(
    value: str,
    *,
    production: bool | None = None,
) -> str:
    """Validate and normalize the Commerce URL used by Agent and MCP.

    Render service references expose an internal ``host:port`` value without
    a scheme. Those addresses use HTTP inside Render's private network. Public
    production endpoints must use HTTPS; local development may use loopback
    HTTP.
    """
    from urllib.parse import urlsplit

    selected_production = production_mode() if production is None else production
    candidate = str(value or "").strip().rstrip("/")
    if not candidate:
        raise RuntimeError("ORDEXA_API_BASE_URL must identify the Commerce API.")

    if "://" not in candidate:
        if not selected_production:
            raise RuntimeError("ORDEXA_API_BASE_URL must be an absolute HTTP(S) URL.")
        # Render Free cannot receive private traffic, so its Agent must use the
        # public service hostname. Public hostnames are upgraded to HTTPS;
        # only Render's single-label host:port references use private HTTP.
        parsed_hostport = urlsplit(f"//{candidate}")
        try:
            port = parsed_hostport.port
        except ValueError as error:
            raise RuntimeError("ORDEXA_API_BASE_URL has an invalid port.") from error
        if (
            parsed_hostport.hostname
            and "." in parsed_hostport.hostname
            and not parsed_hostport.username
            and not parsed_hostport.password
            and not parsed_hostport.path
            and not parsed_hostport.query
            and not parsed_hostport.fragment
        ):
            candidate = f"https://{candidate}"
        else:
            if (
                not parsed_hostport.hostname
                or "." in parsed_hostport.hostname
                or port is None
                or parsed_hostport.username
                or parsed_hostport.password
                or parsed_hostport.path
                or parsed_hostport.query
                or parsed_hostport.fragment
            ):
                raise RuntimeError(
                    "Production ORDEXA_API_BASE_URL must be HTTPS or a Render host:port service reference."
                )
            candidate = f"http://{candidate}"

    parsed = urlsplit(candidate)
    try:
        port = parsed.port
    except ValueError as error:
        raise RuntimeError("ORDEXA_API_BASE_URL has an invalid port.") from error
    host = (parsed.hostname or "").casefold()
    loopback = host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
    if (
        parsed.scheme not in {"http", "https"}
        or not host
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or (selected_production and loopback)
        or (parsed.scheme == "http" and selected_production and ("." in host or port is None or loopback))
        or (parsed.scheme == "http" and not selected_production and not loopback)
    ):
        raise RuntimeError(
            "ORDEXA_API_BASE_URL must use HTTPS in production, except for Render private host:port references."
        )
    if port is not None and not 1 <= port <= 65535:
        raise RuntimeError("ORDEXA_API_BASE_URL has an invalid port.")
    return candidate


def validate_mysql_ca_certificate(value: str | Path | None) -> Path:
    """Require a readable CA file for verified MySQL TLS connections."""
    if not value:
        raise RuntimeError("MySQL requires ORDEXA_MYSQL_CA_CERT for TLS verification.")
    path = Path(value)
    if not path.is_absolute() or not path.is_file():
        raise RuntimeError(
            "ORDEXA_MYSQL_CA_CERT must point to an absolute, readable CA certificate file."
        )
    try:
        with path.open("rb") as certificate:
            if not certificate.read(1):
                raise RuntimeError("ORDEXA_MYSQL_CA_CERT must not be empty.")
    except OSError as error:
        raise RuntimeError(
            "ORDEXA_MYSQL_CA_CERT must point to an absolute, readable CA certificate file."
        ) from error
    return path


def database_connect_args(database_url: str, mysql_ca_cert: str | Path | None = None) -> dict:
    """Return driver-specific connection options with mandatory MySQL verification."""
    from sqlalchemy.engine import make_url

    parsed = make_url(database_url)
    if parsed.get_backend_name() == "sqlite":
        return {"check_same_thread": False, "timeout": 30}
    if parsed.get_backend_name() == "mysql" and parsed.drivername == "mysql+pymysql":
        ca_path = validate_mysql_ca_certificate(
            mysql_ca_cert if mysql_ca_cert is not None else os.getenv("ORDEXA_MYSQL_CA_CERT")
        )
        return {
            "ssl_ca": str(ca_path),
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }
    return {}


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

        commerce = make_url(commerce_database_url)
        if commerce.get_backend_name() == "sqlite":
            commerce_path = Path(commerce.database or "").resolve()
            if resolved == commerce_path:
                raise RuntimeError(
                    "Production Agent checkpoint storage must be separate from the Commerce database."
                )
    return resolved


def validate_checkpoint_database_url(
    value: str | None,
    *,
    production: bool = False,
    direct: bool = False,
) -> str:
    """Validate a separate PostgreSQL URL for LangGraph checkpoints.

    The runtime URL may use Neon's pooled hostname. The controlled setup URL
    must be direct because the saver setup includes CREATE INDEX CONCURRENTLY.
    TLS certificate and hostname validation are mandatory in every mode.
    """
    from sqlalchemy.engine import make_url

    if not value:
        raise RuntimeError("ORDEXA_CHECKPOINT_DATABASE_URL is required.")
    try:
        parsed = make_url(value)
    except Exception as error:
        raise RuntimeError("Checkpoint PostgreSQL URL is invalid.") from error
    if (
        parsed.get_backend_name() != "postgresql"
        or parsed.drivername != "postgresql"
        or not parsed.host
        or not parsed.database
        or not parsed.username
        or not parsed.password
    ):
        raise RuntimeError("Checkpoint URL must identify a PostgreSQL database and credentials.")
    sslmode = parsed.query.get("sslmode")
    if isinstance(sslmode, tuple) or str(sslmode or "").casefold() != "verify-full":
        raise RuntimeError("Checkpoint PostgreSQL requires sslmode=verify-full.")
    if direct and "pooler" in parsed.host.casefold():
        raise RuntimeError("Checkpoint schema setup requires Neon's direct connection URL.")
    if production and parsed.get_backend_name() == "sqlite":
        raise RuntimeError("Production checkpoints require durable PostgreSQL storage.")
    return value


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
