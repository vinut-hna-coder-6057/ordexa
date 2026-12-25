# Ordexa

Ordexa is the India AI Open Round 2 Twiggy Genie project. It connects a React food ordering experience to a FastAPI Agent API, an authenticated MCP server, and a FastAPI Commerce API.

## Architecture

```text
Browser (React/Vite) ──> Agent API (FastAPI/LangGraph) ──> MCP server ──> Commerce API ──> SQLite
       └──────────────────────────────────────────────────> Commerce API
```

The browser uses Commerce directly for login, profile, cart, checkout, and order lifecycle operations. Conversational restaurant/menu/cart requests go through the Agent API and MCP tools. Commerce remains authoritative for user ownership, catalog prices, dietary/allergen checks, cart state, previews, approval, and order status. See [ARCHITECTURE.md](ARCHITECTURE.md) for component boundaries and data-model trade-offs.

## Local setup

Requirements: Python 3.11 or newer, Node.js 18 or newer, and the repository's Python environments and frontend dependencies.

1. Create a root `.env` from [.env.example](.env.example), then set a private `ORDEXA_JWT_SECRET` (at least 32 characters with high entropy) and a Gemini API key if conversational AI is needed. The file is ignored by Git. Never put credentials in frontend variables.
2. The backend services load that root `.env` by an absolute path. Existing operating-system environment values take precedence. Production can provide environment variables without a `.env` file.
3. Initialize a new local Commerce database only when intended: from `backend/`, run `python -m alembic upgrade head`. This changes the configured database; inspect `ORDEXA_DATABASE_URL` first. The default is `backend/data/ordexa_commerce.sqlite3`.
4. Run the services in separate PowerShell terminals from the repository root:

```powershell
backend\.venv-agent\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8002
backend\.venv-agent\Scripts\python.exe -m uvicorn agent_api.main:app --app-dir backend --host 127.0.0.1 --port 8003
```

The MCP server is started by the Agent API. Its default transport is stdio. For a standalone local remote MCP server, use a third terminal:

```powershell
$env:ORDEXA_MCP_TRANSPORT = 'streamable-http'
backend\.venv-mcp\Scripts\python.exe backend\mcp_server\server.py
```

The remote endpoint is `http://127.0.0.1:8004/mcp`. It expects a valid Ordexa bearer token. Keep this local unless you separately configure a protected deployment. The required competition tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`; `remove_from_cart` is also available.

From `frontend/`, run `npm run dev`; Vite defaults to `http://localhost:5173`. The frontend API URL settings are `VITE_COMMERCE_API_URL` (default `http://127.0.0.1:8002`) and `VITE_AGENT_API_URL` (default `http://127.0.0.1:8003`). These are URLs only.

Register a local test account through the frontend. Do not use personal or production account data for tests. The browser stores conversation display state locally; Agent context and Commerce records have separate server-side storage.

## Tests and evaluation

From `backend/`, run `python -m pytest`. From `frontend/`, run `npm test`, `npm run test:e2e`, and `npm run build`.

The official 40-intent dataset is not checked into this repository. Point `ORDEXA_OFFICIAL_DATASET_DIR` to a separately obtained, extracted official dataset to run its integrity checks. The evaluation runner supports mock/reporting mode and genuine Agent integration mode. Integration mode creates one evaluation identity per intent and must only run against a deliberately isolated temporary Commerce database and matching isolated services. It was not run as part of this documentation update; no evaluation score is claimed. See `python -m app.evaluation.runner --help` from `backend/` for options and required safeguards.

The Commerce evaluation-token endpoint is `POST /api/eval/token` with JSON fields `diet`, `allergens`, `city`, and `budget`. It creates a persistent evaluation user and returns a bearer token; call it only against an isolated evaluation database, and handle the returned token as a secret. Do not paste it into logs, chat, or a committed file.

## Current limitations

- Conversational response quality depends on Gemini configuration and has not been certified across all 40 official intents in a live integration evaluation.
- Delivery ETA is an estimate based on configured coordinates and server-side distance/speed assumptions, not live navigation.
- The bundled dataset supports its listed cities; unsupported locations can return no matching restaurants.
- No production deployment, payment integration, or external restaurant fulfillment is claimed here.

## AI use

AI is used for natural-language interpretation and conversational responses. Commerce and its services remain authoritative for business rules and state-changing operations. See [docs/AI_USAGE.md](docs/AI_USAGE.md) for a concise use and verification record.
