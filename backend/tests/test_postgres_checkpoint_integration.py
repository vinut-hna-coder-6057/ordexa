"""Opt-in integration coverage for an explicitly isolated local PostgreSQL DB.

Set ORDEXA_TEST_CHECKPOINT_DATABASE_URL only to a loopback PostgreSQL database
whose name starts with ``ordexa_test_checkpoint_``. This suite never accepts a
Neon, TiDB, or other remote hostname.
"""
from __future__ import annotations

import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy.engine import make_url


TEST_URL = os.getenv("ORDEXA_TEST_CHECKPOINT_DATABASE_URL")


def _isolated_test_url() -> str:
    if not TEST_URL:
        pytest.skip("No isolated local PostgreSQL checkpoint test database configured.")
    parsed = make_url(TEST_URL)
    if (
        parsed.get_backend_name() != "postgresql"
        or parsed.host not in {"localhost", "127.0.0.1", "::1"}
        or not (parsed.database or "").startswith("ordexa_test_checkpoint_")
    ):
        pytest.fail("Checkpoint integration tests require a dedicated loopback test database.")
    return TEST_URL


def test_postgres_checkpoint_serializer_round_trips_messages_and_tool_calls():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    messages = [
        HumanMessage(content="Find vegetarian restaurants."),
        AIMessage(
            content="",
            tool_calls=[
                {"name": "search_restaurants", "args": {"city": "Bengaluru"}, "id": "call-1"}
            ],
        ),
        ToolMessage(
            content='{"restaurants": []}',
            tool_call_id="call-1",
            name="search_restaurants",
        ),
    ]
    serializer = JsonPlusSerializer(allowed_msgpack_modules=None)
    restored = serializer.loads_typed(serializer.dumps_typed(messages))

    assert isinstance(restored[0], HumanMessage)
    assert isinstance(restored[1], AIMessage)
    assert restored[1].tool_calls == messages[1].tool_calls
    assert isinstance(restored[2], ToolMessage)
    assert restored[2].content == messages[2].content


def test_postgres_checkpoint_restart_serialization_concurrency_and_user_isolation():
    url = _isolated_test_url()

    async def exercise():
        from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
        from langgraph.checkpoint.base import empty_checkpoint
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
        from psycopg.rows import dict_row
        from psycopg_pool import AsyncConnectionPool

        suffix = uuid4().hex
        user_a_thread = f"user-a:{suffix}"
        user_b_thread = f"user-b:{suffix}"

        async with AsyncPostgresSaver.from_conn_string(url) as setup_saver:
            await setup_saver.setup()

        async with AsyncConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=5,
            kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
            open=False,
        ) as pool:
            saver = AsyncPostgresSaver(
                pool, serde=JsonPlusSerializer(allowed_msgpack_modules=None)
            )

            async def save(thread_id, content):
                checkpoint = empty_checkpoint()
                checkpoint["channel_values"] = {
                    "messages": [
                        HumanMessage(content=content),
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "search_restaurants",
                                    "args": {"city": "Bengaluru"},
                                    "id": f"call-{suffix}",
                                }
                            ],
                        ),
                        ToolMessage(
                            content='{"restaurants": []}',
                            tool_call_id=f"call-{suffix}",
                            name="search_restaurants",
                        ),
                    ]
                }
                config = {"configurable": {"thread_id": thread_id}}
                return await saver.aput(config, checkpoint, {"source": "test"}, {})

            await asyncio.gather(
                save(user_a_thread, "private user A message"),
                save(user_b_thread, "private user B message"),
                save(f"user-a:{suffix}:second", "concurrent second session"),
            )

        # A fresh pool/saver models Agent process restart and verifies saved
        # message and tool-call payloads round-trip through the package serde.
        async with AsyncConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=5,
            kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
            open=False,
        ) as restarted_pool:
            restarted = AsyncPostgresSaver(
                restarted_pool, serde=JsonPlusSerializer(allowed_msgpack_modules=None)
            )
            a = await restarted.aget_tuple({"configurable": {"thread_id": user_a_thread}})
            b = await restarted.aget_tuple({"configurable": {"thread_id": user_b_thread}})
            assert a is not None and b is not None
            a_messages = a.checkpoint["channel_values"]["messages"]
            b_messages = b.checkpoint["channel_values"]["messages"]
            assert isinstance(a_messages[0], HumanMessage)
            assert a_messages[0].content == "private user A message"
            assert isinstance(a_messages[1], AIMessage)
            assert a_messages[1].tool_calls[0]["name"] == "search_restaurants"
            assert isinstance(a_messages[2], ToolMessage)
            assert b_messages[0].content == "private user B message"
            assert "private user B" not in str(a_messages)
            assert "private user A" not in str(b_messages)

    asyncio.run(exercise())
