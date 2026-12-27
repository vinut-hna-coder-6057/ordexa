"""Explicit, one-shot LangGraph checkpoint schema setup for Neon PostgreSQL.

Run this from a controlled environment with
ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL set to Neon's direct connection URL.
The Agent runtime uses ORDEXA_CHECKPOINT_DATABASE_URL and never runs DDL.
"""
from __future__ import annotations

import asyncio
import os

from app.config import load_environment, validate_checkpoint_database_url


async def setup_checkpoint_schema() -> None:
    load_environment()
    direct_url = validate_checkpoint_database_url(
        os.getenv("ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL"),
        production=True,
        direct=True,
    )
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    try:
        async with AsyncPostgresSaver.from_conn_string(direct_url) as checkpointer:
            await checkpointer.setup()
    except Exception:
        raise RuntimeError(
            "Checkpoint schema setup failed; verify the direct Neon URL and schema privileges."
        ) from None


def main() -> None:
    asyncio.run(setup_checkpoint_schema())
    print("LangGraph PostgreSQL checkpoint schema setup completed.")


if __name__ == "__main__":
    main()
