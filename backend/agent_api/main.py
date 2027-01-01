
import asyncio
import logging
import os
import re
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
import json
import httpx
from fastapi.security import HTTPAuthorizationCredentials
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.auth import bearer_scheme, get_current_user
from app.security import jwt_secret
from app.config import (
    cors_origins,
    load_environment,
    normalize_commerce_api_base_url,
    production_mode,
    validate_checkpoint_database_url,
)
from app.database import EVALUATION_MODE
from app.evaluation.storage import (
    CHECKPOINT_ENV_NAME,
    EVALUATION_DATA_DIR,
    expected_evaluation_checkpoint,
    resolve_checkpoint_path,
)

from agent_api.schemas import ChatRequest, ChatResponse
from agent_api.service import (
    GeminiInitializationError,
    MCPConnectionError,
    build_agent,
)


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_environment()
if production_mode():
    jwt_secret()
NORMAL_CHECKPOINT_DB_PATH = BACKEND_DIR / "data" / "ordexa_checkpoints.sqlite3"
configured_checkpoint_path = os.getenv(CHECKPOINT_ENV_NAME)
if production_mode() and not EVALUATION_MODE:
    configured_checkpoint_path = None
CHECKPOINT_DB_PATH = resolve_checkpoint_path(
    configured_checkpoint_path,
    NORMAL_CHECKPOINT_DB_PATH,
    evaluation_mode=EVALUATION_MODE,
)


def _configured_checkpoint_database_url() -> str | None:
    value = os.getenv("ORDEXA_CHECKPOINT_DATABASE_URL")
    if EVALUATION_MODE:
        return None
    if production_mode():
        return validate_checkpoint_database_url(value, production=True)
    return (
        validate_checkpoint_database_url(value)
        if value
        else None
    )


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ordexa-agent-api")


async def _commerce_is_ready() -> bool:
    try:
        commerce_base_url = normalize_commerce_api_base_url(
            os.getenv("ORDEXA_API_BASE_URL"),
            production=True,
        )
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{commerce_base_url}/api/v1/ready")
        payload = response.json()
        return response.status_code == 200 and isinstance(payload, dict) and payload.get("ready") is True
    except Exception:
        return False


def _safe_error_message(error: Exception) -> str:
    message = str(error)
    for name in (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "ORDEXA_DATABASE_URL",
        "ORDEXA_CHECKPOINT_DATABASE_URL",
        "ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL",
        "ORDEXA_JWT_SECRET",
    ):
        secret = os.getenv(name)
        if secret:
            message = message.replace(secret, "[REDACTED]")
    message = re.sub(r"(?i)([?&]key=)[^&\s]+", r"\1[REDACTED]", message)
    message = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", message)
    return message[:500]


def _safe_error_traceback(error: Exception) -> str:
    details = "".join(
        traceback.format_exception(type(error), error, error.__traceback__)
    )
    for name in (
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "ORDEXA_DATABASE_URL",
        "ORDEXA_CHECKPOINT_DATABASE_URL",
        "ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL",
        "ORDEXA_JWT_SECRET",
    ):
        secret = os.getenv(name)
        if secret:
            details = details.replace(secret, "[REDACTED]")
    details = re.sub(r"(?i)([?&]key=)[^&\s]+", r"\1[REDACTED]", details)
    details = re.sub(r"AIza[0-9A-Za-z_-]{20,}", "[REDACTED]", details)
    return details


@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Starting Ordexa Agent API...")
    app.state.agent = None
    app.state.checkpointer = None
    checkpoint_url = None
    checkpoint_failure = (
        "postgres_checkpoint_initialization"
        if production_mode() and not EVALUATION_MODE
        else "sqlite_checkpoint_initialization"
    )
    startup_yielded = False

    try:
        checkpoint_url = _configured_checkpoint_database_url()
        checkpoint_failure = (
            "postgres_checkpoint_initialization"
            if checkpoint_url
            else "sqlite_checkpoint_initialization"
        )

        @asynccontextmanager
        async def checkpoint_context():
            if checkpoint_url:
                from psycopg.rows import dict_row
                from psycopg_pool import AsyncConnectionPool
                from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
                from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

                pool = AsyncConnectionPool(
                    conninfo=checkpoint_url,
                    min_size=1,
                    max_size=5,
                    timeout=10,
                    max_idle=240,
                    max_lifetime=1800,
                    kwargs={
                        "autocommit": True,
                        "row_factory": dict_row,
                        "prepare_threshold": 0,
                    },
                    open=False,
                )
                try:
                    await pool.open(wait=True, timeout=10)
                    checkpointer = AsyncPostgresSaver(
                        pool,
                        serde=JsonPlusSerializer(allowed_msgpack_modules=None),
                    )
                    # Setup is intentionally performed only by the separately
                    # controlled schema command, never by application startup.
                    async for _ in checkpointer.alist(
                        {"configurable": {"thread_id": "__ordexa_readiness_probe__"}},
                        limit=1,
                    ):
                        break
                    yield checkpointer
                finally:
                    await pool.close()
            else:
                CHECKPOINT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
                async with AsyncSqliteSaver.from_conn_string(
                    str(CHECKPOINT_DB_PATH)
                ) as checkpointer:
                    await checkpointer.setup()
                    yield checkpointer

        async with checkpoint_context() as checkpointer:
            app.state.checkpointer = checkpointer
            try:
                try:
                    app.state.agent = await build_agent(checkpointer)
                    app.state.agent_failure = None
                    logger.info("Ordexa LangGraph agent initialized.")
                except Exception as error:
                    if isinstance(error, GeminiInitializationError):
                        app.state.agent_failure = "gemini_initialization"
                        stage = "Gemini initialization"
                    elif isinstance(error, MCPConnectionError):
                        app.state.agent_failure = "mcp_connection"
                        stage = "MCP connection or tool discovery"
                    else:
                        app.state.agent_failure = "agent_initialization"
                        stage = "agent initialization"
                    logger.error(
                        "Ordexa startup failed during %s (%s): %s",
                        stage,
                        type(error).__name__,
                        _safe_error_message(error),
                    )
            except Exception as error:
                app.state.agent = None
                app.state.agent_failure = checkpoint_failure
                logger.error(
                    "Checkpoint initialization failed (%s): %s",
                    type(error).__name__,
                    _safe_error_message(error),
                )

            startup_yielded = True
            yield
    except Exception as error:
        if startup_yielded:
            raise
        app.state.agent = None
        app.state.checkpointer = None
        app.state.agent_failure = checkpoint_failure
        logger.error(
            "Checkpoint startup failed (%s): %s",
            type(error).__name__,
            _safe_error_message(error),
        )
        startup_yielded = True
        yield
    finally:
        app.state.agent = None
        app.state.checkpointer = None
        logger.info("Ordexa Agent API shutting down.")


app = FastAPI(
    title="Ordexa AI Agent API",
    description="HTTP interface for the Ordexa Gemini and LangGraph agent.",
    version="1.0.0",
    lifespan=lifespan,
)


def _safe_tool_summary(name: str, value, *, arguments: bool = False) -> str:
    """Build a short display summary without forwarding raw tool payloads."""
    if arguments:
        safe = {
            "search_restaurants": ("city", "cuisine", "min_rating", "open_only", "max_price_band"),
            "get_menu": ("restaurant_id",),
            "add_to_cart": ("dish_id", "quantity"),
            "remove_from_cart": ("dish_id", "quantity", "remove_all"),
            # Do not surface exact destination coordinates in the activity UI.
            "preview_order": (),
            "place_order": (),
            "track_order": (),
            "preview_cancellation": ("order_id",),
            "confirm_cancellation": ("order_id",),
            "view_cart": (),
        }.get(name, ())
        details = [f"{key}: {value[key]}" for key in safe if key in value and value[key] not in (None, "")]
        return ", ".join(details) or "Request sent"
    try:
        data = json.loads(value) if isinstance(value, str) else value
    except (ValueError, TypeError):
        data = None
    if isinstance(data, dict):
        if (
            name == "preview_order"
            and data.get("status") == "needs_clarification"
            and data.get("code") == "delivery_address_incomplete"
        ):
            return (
                "Please provide the street or locality and any house/building details. "
                "A city name alone is not enough to create an order preview."
            )
        if data.get("status") == "error":
            known = {
                "dietary_restriction": "This dish does not match your dietary preference.",
                "allergen_restriction": "This dish conflicts with an allergy in your profile.",
                "dish_allergen_data_invalid": "This dish’s allergen information is unavailable, so it cannot be added safely.",
                "dish_diet_data_invalid": "This dish’s dietary information is unavailable, so it cannot be added safely.",
            }
            return known.get(data.get("code"), "Commerce rejected this action.")
        if name == "search_restaurants":
            return f"Found {data.get('count', len(data.get('restaurants', [])))} restaurants"
        if name == "get_menu":
            return f"Loaded {data.get('total', len(data.get('dishes', [])))} menu items"
        if name in {"view_cart", "add_to_cart", "remove_from_cart"}:
            if "total" not in data:
                return "Cart pricing unavailable"
            if "item_count" not in data:
                return f"Cart total ₹{data['total']}"
            return f"Cart has {data['item_count']} items · total ₹{data['total']}"
        if name == "preview_order":
            if "total" not in data:
                return "Preview pricing unavailable"
            summary = f"Preview total ₹{data['total']}"
            if data.get("eta_available") is False:
                return f"{summary} · ETA unavailable"
            if (
                data.get("eta_available") is True
                and data.get("prep_minutes") is not None
                and data.get("travel_minutes") is not None
                and data.get("eta_minutes") is not None
            ):
                summary += (
                    f" · prep {data['prep_minutes']} min"
                    f" · travel {data['travel_minutes']} min"
                    f" · estimated total ETA {data['eta_minutes']} minutes"
                )
            else:
                summary += " · ETA unavailable"
            return summary
        if name == "place_order":
            status = data.get("status")
            if not status:
                return "Placement result unavailable"
            if status == "placed":
                return f"Order placed · status {status}"
            return f"Placement status: {status}"
        if name == "track_order":
            status = data.get("status")
            return f"Order status: {status}" if status else "Order status unavailable"
        if name == "preview_cancellation":
            status = data.get("status")
            return f"Cancellation preview · order {data.get('order_id')} · status {status}" if status else "Cancellation preview unavailable"
        if name == "confirm_cancellation":
            status = data.get("status")
            if not status:
                return "Cancellation result unavailable"
            if status == "cancelled":
                return "Order cancelled"
            return f"Order status: {status}"
        return "Completed"
    return "Completed"


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _tool_payload(value):
    """Normalize MCP/LangChain tool output enough to inspect its status."""
    if getattr(value, "isError", False) or getattr(value, "is_error", False):
        return {"status": "error"}
    content = getattr(value, "content", value)
    if isinstance(content, dict):
        return content
    if isinstance(content, list):
        text_parts = []
        for part in content:
            text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if isinstance(text, str):
                text_parts.append(text)
        content = "\n".join(text_parts)
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except (ValueError, TypeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _tool_failed(value) -> bool:
    return (
        getattr(value, "status", None) == "error"
        or getattr(value, "isError", False)
        or getattr(value, "is_error", False)
        or (_tool_payload(value) or {}).get("status") == "error"
    )


def _tool_content(value):
    content = getattr(value, "content", value)
    if isinstance(content, list):
        text_parts = []
        for part in content:
            text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if isinstance(text, str):
                text_parts.append(text)
        return "\n".join(text_parts)
    return content


def _safe_commerce_validation(content) -> str | None:
    content = _tool_content(content)
    text = content if isinstance(content, str) else str(content)
    known_messages = (
        "This dish does not match your dietary preference.",
        "This dish is not marked Jain-friendly.",
        "This dish conflicts with an allergy in your profile.",
        "This dish’s dietary information is unavailable, so it cannot be added safely.",
        "This dish’s allergen information is unavailable, so it cannot be added safely.",
        "Your allergy preferences could not be verified. Update your profile before ordering.",
        "Your dietary preference could not be verified. Update your profile before ordering.",
        "This preview has not been explicitly approved by you.",
        "A separate acknowledgement of the exact over-budget total is required.",
        "A separate acknowledgement of the exact total above ₹2,000 is required.",
        "Your profile preferences or budget changed. Create a fresh preview.",
        "Your cart has changed. Please preview your order again.",
        "Menu prices or details changed. Create a fresh preview.",
    )
    return next((message for message in known_messages if message in text), None)

# Allow the local Vite development server to call the Agent API directly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/v1/assistant/health")
@app.get("/api/v1/assistant/ready")
async def health_check(request: Request):

    agent_ready = request.app.state.agent is not None
    commerce_ready = await _commerce_is_ready() if production_mode() else True

    body = {
        "status": "healthy" if agent_ready and commerce_ready else "unavailable",
        "service": "Ordexa Agent API",
        "agent_ready": agent_ready,
        "commerce_ready": commerce_ready,
        "evaluation_mode": EVALUATION_MODE,
        "storage_isolated": (
            EVALUATION_MODE
            and CHECKPOINT_DB_PATH == expected_evaluation_checkpoint(EVALUATION_DATA_DIR)
        ),
    }
    if not agent_ready or not commerce_ready:
        body["failure_stage"] = (
            getattr(request.app.state, "agent_failure", "agent_initialization")
            if not agent_ready
            else "commerce_readiness"
        )
        return JSONResponse(status_code=503, content=body)
    return body


@app.get("/api/v1/assistant/live")
async def liveness_check():
    return {"status": "healthy", "service": "Ordexa Agent API"}


@app.post(
    "/api/v1/assistant/chat",
    response_model=ChatResponse,
)
async def chat(
    payload: ChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    user=Depends(get_current_user),
):

    if request.app.state.checkpointer is None or request.app.state.agent is None:
        failure = getattr(request.app.state, "agent_failure", None)
        detail = {
            "gemini_initialization": "Gemini initialization failed.",
            "mcp_connection": "MCP server connection or tool discovery failed.",
            "sqlite_checkpoint_initialization": "SQLite checkpoint initialization failed.",
            "postgres_checkpoint_initialization": "PostgreSQL checkpoint storage is unavailable or not initialized.",
        }.get(failure, "Ordexa AI agent is currently unavailable.")
        raise HTTPException(
            status_code=503,
            detail=detail,
        )

    message = payload.message.strip()

    if not message:
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    profile = user.profile
    agent = await build_agent(
        request.app.state.checkpointer,
        access_token=credentials.credentials,
        profile={
            "dietary_preference": profile.dietary_preference,
            "city": profile.city,
            "allergens": profile.allergens,
            "default_order_budget": str(profile.default_order_budget),
            # Tell the model whether a destination is on file without sending
            # the address itself. MCP resolves the authenticated profile when
            # preview_order is called without an explicit alternate address.
            "delivery_address_available": bool(
                getattr(profile, "delivery_address", "")
            ),
        },
    )

    # Namespace sessions so two users cannot share a LangGraph checkpoint.
    config = {
        "configurable": {
            "thread_id": f"{user.id}:{payload.session_id}"
        }
    }

    try:
        result = await asyncio.wait_for(
            agent.ainvoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": message,
                        }
                    ]
                },
                config=config,
            ),
            timeout=120,
        )

        tool_errors = [
            message
            for message in result["messages"]
            if getattr(message, "type", None) == "tool"
            and _tool_failed(message)
        ]
        if tool_errors:
            tool_names = sorted({message.name for message in tool_errors})
            safe_validation = next(
                (
                    detail
                    for tool_error in tool_errors
                    if (detail := _safe_commerce_validation(tool_error.content))
                ),
                None,
            )
            if safe_validation:
                raise HTTPException(
                    status_code=400,
                    detail={"code": "commerce_policy", "message": safe_validation},
                )
            for tool_error in tool_errors:
                logger.error(
                    "MCP tool execution failed; tool=%s detail=%s",
                    tool_error.name,
                    _safe_error_message(
                        RuntimeError(str(tool_error.content))
                    ),
                )
            if "remove_from_cart" in tool_names:
                detail = (
                    "Cart removal could not be completed. Check the cart "
                    "item and quantity, then try again."
                )
            elif "search_restaurants" in tool_names:
                detail = (
                    "Restaurant search could not reach the Commerce API. "
                    "Check that it is running on port 8002 and retry."
                )
            else:
                detail = (
                    "A Commerce operation failed. Check the request details "
                    "and try again."
                )
            raise HTTPException(
                status_code=502,
                detail=detail,
            )

        # Extract the final assistant response.
        reply = ""

        for msg in reversed(result["messages"]):

            if msg.type != "ai":
                continue

            content = msg.content

            if isinstance(content, str):
                reply = content

            elif isinstance(content, list):
                text_parts = []

                for part in content:
                    if (
                        isinstance(part, dict)
                        and part.get("type") == "text"
                    ):
                        text_parts.append(part.get("text", ""))

                reply = "\n".join(text_parts)

            if reply:
                break

        if not reply:
            raise RuntimeError(
                "Agent returned no final response."
            )

        call_by_id = {
            call.get("id"): call.get("args", {})
            for message in result["messages"]
            for call in getattr(message, "tool_calls", [])
            if call.get("id")
        }

        return ChatResponse(
            session_id=payload.session_id,
            reply=reply,
            status="success",
            tool_calls=[
                {
                    "name": message.name,
                    "status": getattr(message, "status", "success"),
                    "arguments": call_by_id.get(message.tool_call_id, {}),
                    "result": message.content,
                }
                for message in result["messages"]
                if getattr(message, "type", None) == "tool"
            ],
            usage=None,
        )

    except asyncio.TimeoutError:
        logger.warning("Agent request timed out.")

        raise HTTPException(
            status_code=504,
            detail="The assistant took too long to respond.",
        )

    except HTTPException:
        raise

    except Exception as error:
        error_module = type(error).__module__
        error_name = type(error).__name__
        traceback_files = [
            frame.filename.replace("\\", "/").lower()
            for frame in traceback.extract_tb(error.__traceback__)
        ]
        caused_by_gemini = any(
            "google/genai/" in filename or "langchain_google_genai" in filename
            for filename in traceback_files
        )
        if (
            error_module.startswith(("google", "langchain_google_genai"))
            or "Google" in error_name
            or caused_by_gemini
        ):
            stage = "Gemini request"
            detail = "Gemini request failed."
        else:
            stage = "Agent execution"
            detail = "The assistant could not process your request."
        logger.error(
            "%s failed (%s): %s\n%s",
            stage,
            error_name,
            _safe_error_message(error),
            _safe_error_traceback(error),
        )

        raise HTTPException(
            status_code=502,
            detail=detail,
        )


@app.post("/api/v1/assistant/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    user=Depends(get_current_user),
):
    """Stream actual model text and sanitized MCP tool lifecycle events."""
    if request.app.state.checkpointer is None or request.app.state.agent is None:
        raise HTTPException(status_code=503, detail="Ordexa AI agent is currently unavailable.")
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    profile = user.profile
    agent = await build_agent(
        request.app.state.checkpointer,
        access_token=credentials.credentials,
        profile={
            "dietary_preference": profile.dietary_preference,
            "city": profile.city,
            "allergens": profile.allergens,
            "default_order_budget": str(profile.default_order_budget),
        },
    )
    config = {"configurable": {"thread_id": f"{user.id}:{payload.session_id}"}}

    async def events():
        tool_failed = False
        try:
            async with asyncio.timeout(120):
                async for event in agent.astream_events(
                    {"messages": [{"role": "user", "content": message}]},
                    config=config,
                    version="v2",
                ):
                    if await request.is_disconnected():
                        return
                    kind = event.get("event")
                    name = event.get("name", "")
                    data = event.get("data", {})
                    if kind == "on_tool_start":
                        trace = {
                            "name": name,
                            "summary": _safe_tool_summary(name, data.get("input") or {}, arguments=True),
                        }
                        if event.get("run_id"):
                            trace["call_id"] = str(event["run_id"])
                        yield _sse("tool_start", trace)
                    elif kind == "on_tool_end":
                        output = data.get("output")
                        failed = _tool_failed(output)
                        if failed:
                            tool_failed = True
                        trace = {
                            "name": name,
                            "status": "failed" if failed else "completed",
                            "summary": _safe_tool_summary(name, getattr(output, "content", output)),
                        }
                        if event.get("run_id"):
                            trace["call_id"] = str(event["run_id"])
                        yield _sse("tool_result", trace)
                    elif kind == "on_tool_error":
                        tool_failed = True
                        trace = {
                            "name": name, "status": "failed", "summary": "This action could not be completed.",
                        }
                        if event.get("run_id"):
                            trace["call_id"] = str(event["run_id"])
                        yield _sse("tool_result", trace)
                    elif kind == "on_chat_model_stream":
                        if tool_failed:
                            continue
                        chunk = data.get("chunk")
                        content = getattr(chunk, "content", "")
                        if isinstance(content, str) and content:
                            yield _sse("text", {"text": content})
                        elif isinstance(content, list):
                            for part in content:
                                if isinstance(part, dict) and part.get("type") == "text" and part.get("text"):
                                    yield _sse("text", {"text": part["text"]})
            if tool_failed:
                yield _sse("error", {"message": "A Commerce operation failed. Please retry."})
            else:
                yield _sse("done", {"session_id": payload.session_id})
        except asyncio.TimeoutError:
            yield _sse("error", {"message": "The assistant took too long to respond."})
        except Exception as error:
            logger.error("Streaming agent execution failed (%s): %s", type(error).__name__, _safe_error_message(error))
            yield _sse("error", {"message": "The assistant could not complete this response."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
