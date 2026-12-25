# Ordexa architecture

## Request paths

```text
                         ┌─────────────┐
                         │ React client│
                         └──────┬──────┘
                     direct API│        │chat stream
                               v        v
                      ┌────────────┐  ┌─────────────────┐
                      │ Commerce API│  │ Agent API       │
                      │ FastAPI     │  │ FastAPI/LangGraph│
                      └──────┬─────┘  └────────┬────────┘
                             │                  │ MCP client
                             │                  v
                             │          ┌─────────────────┐
                             └─────────>│ MCP server      │
                                        │ stdio or HTTP   │
                                        └────────┬────────┘
                                                 │ authenticated HTTP
                                                 └──────> Commerce API
```

The frontend talks directly to Commerce for authentication, profile, cart, checkout and order tracking. Chat messages go to the Agent API, which runs LangGraph and calls typed MCP tools. The MCP server forwards user-scoped calls to Commerce with the caller's bearer token. Agent and Commerce share JWT validation configuration; the Agent's checkpoint database is distinct from the Commerce database.

## Components

- `frontend/`: React and Vite. Stores display-side conversations in browser local storage under user-scoped keys. The API client attaches the signed-in bearer token.
- `backend/app/`: Commerce FastAPI, SQLAlchemy models, request schemas, authentication, business services, and routers.
- `backend/agent_api/`: streaming chat endpoint, Agent construction, profile/context handling, and MCP client lifecycle.
- `backend/mcp_server/`: competition tools and their input schemas. Streamable HTTP is exposed at `/mcp` when `ORDEXA_MCP_TRANSPORT=streamable-http`; stdio is the default.
- `backend/migrations/`: Alembic history for the Commerce schema.
- `backend/app/evaluation/runner.py`: official-intent loading, API integration driver, and observable evidence grading.

## Data and ownership

Commerce stores users and profile preferences, catalog restaurants and dishes, carts and cart items, order previews/approval records, and orders. User-owned records are scoped to the authenticated user. Catalog data is shared reference data. Prices and order totals are recalculated by Commerce from the catalog and stored cart quantities; the Agent does not write directly to the database.

SQLite is the local default for Commerce. `ORDEXA_DATABASE_URL` can redirect Commerce and must be set consistently for all processes that need the same records. Agent checkpoint storage is separately configured by the Agent API's checkpoint path and is not the Commerce database. Never point tests or evaluation at a normal application database.

## Security and order flow

The root `.env` is loaded for local development by a shared backend config module using an absolute repository-root path and `override=False`; operating-system environment variables therefore win. Production can omit `.env` and inject environment values. The same `ORDEXA_JWT_SECRET` validates tokens at Commerce, Agent and MCP boundaries. Secret strength validation remains in `backend/app/security.py`.

Order placement uses Commerce-generated previews and explicit authenticated approval and acknowledgement records. Placement requires the relevant preview confirmation identifier and is revalidated against current profile/cart/catalog state. Chat text alone cannot create an approval. Dietary and allergen restrictions are checked against dish metadata by Commerce.

## Design trade-offs and limits

- SQLite keeps local setup simple; it is not a claim of production-scale concurrent storage.
- A browser conversation transcript and LangGraph checkpoints are separate from Commerce records. The authenticated user ID scopes Agent context.
- MCP provides a typed assistant boundary while Commerce remains the source of truth. This adds a network hop but keeps authorization and business rules in one service.
- ETA uses server-side distance and speed assumptions when coordinates are available. It is not a live route or traffic estimate.
- Restaurant price bands are discovery metadata; final affordability uses actual dish/cart totals and known Commerce fees.
- The official evaluation has not been run with live Gemini integration in this environment. No score or complete intent coverage is asserted.
