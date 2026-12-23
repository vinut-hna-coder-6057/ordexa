
import asyncio
import logging
import os
import re
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agent_api.schemas import ChatRequest, ChatResponse
from agent_api.service import (
    GeminiInitializationError,
    MCPConnectionError,
    build_agent,
)


BACKEND_DIR = Path(__file__).resolve().parents[1]
CHECKPOINT_DB_PATH = BACKEND_DIR / "data" / "ordexa_checkpoints.sqlite3"


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ordexa-agent-api")


def _safe_error_message(error: Exception) -> str:
    message = str(error)
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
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
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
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
    app.state.agent_failure = "sqlite_checkpoint_initialization"
    startup_yielded = False

    try:
        CHECKPOINT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(
            str(CHECKPOINT_DB_PATH)
        ) as checkpointer:
            app.state.checkpointer = checkpointer
            try:
                await checkpointer.setup()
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
                app.state.agent_failure = "sqlite_checkpoint_initialization"
                logger.error(
                    "SQLite checkpoint initialization failed (%s): %s",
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
        app.state.agent_failure = "sqlite_checkpoint_initialization"
        logger.error(
            "SQLite checkpoint startup failed (%s): %s",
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

# Allow the local Vite development server to call the Agent API directly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/v1/assistant/health")
async def health_check(request: Request):

    agent_ready = request.app.state.agent is not None

    body = {
        "status": "healthy" if agent_ready else "unavailable",
        "service": "Ordexa Agent API",
        "agent_ready": agent_ready,
    }
    if not agent_ready:
        body["failure_stage"] = getattr(
            request.app.state,
            "agent_failure",
            "agent_initialization",
        )
        return JSONResponse(status_code=503, content=body)
    return body


@app.post(
    "/api/v1/assistant/chat",
    response_model=ChatResponse,
)
async def chat(
    payload: ChatRequest,
    request: Request,
):

    agent = request.app.state.agent

    if agent is None:
        failure = getattr(request.app.state, "agent_failure", None)
        detail = {
            "gemini_initialization": "Gemini initialization failed.",
            "mcp_connection": "MCP server connection or tool discovery failed.",
            "sqlite_checkpoint_initialization": "SQLite checkpoint initialization failed.",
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

    # Each session ID represents a separate conversation.
    config = {
        "configurable": {
            "thread_id": payload.session_id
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
            and getattr(message, "status", None) == "error"
        ]
        if tool_errors:
            tool_names = sorted({message.name for message in tool_errors})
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

        return ChatResponse(
            session_id=payload.session_id,
            reply=reply,
            status="success",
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
