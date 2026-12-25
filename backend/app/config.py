"""Shared environment loading for the local Ordexa services."""

from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROOT_ENV_FILE = PROJECT_ROOT / ".env"


def load_environment(env_file: str | Path | None = None) -> bool:
    """Load the repository root .env without overriding process variables.

    Production deployments can omit the file and provide configuration through
    the process environment. No defaults or generated secrets are introduced.
    """
    path = Path(env_file) if env_file is not None else ROOT_ENV_FILE
    return load_dotenv(dotenv_path=path, override=False)
