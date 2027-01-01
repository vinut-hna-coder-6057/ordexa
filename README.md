# Ordexa — Twiggy Genie

> **Competition project:** Twiggy Genie — order food through a natural-language AI assistant using the Model Context Protocol (MCP).

Ordexa is an AI-powered conversational food-ordering application. Users can discover restaurants, explore menus, manage carts, preview orders, explicitly approve checkout, place orders, and track or cancel orders through a conversational assistant.

The application combines a Gemini-powered Agent, typed MCP tools, and a Commerce API with user-specific authentication and business-rule validation.

## Live Application

| Component | Platform | URL |
|---|---|---|
| Web frontend | Vercel | https://ordexa-gamma.vercel.app/ |
| Commerce API | Render | https://ordexa-commerce.onrender.com |
| Agent API | Render | https://ordexa-agent.onrender.com |
| Remote MCP | Render service configured in `render.yaml`; hostname assigned by Render |

### Health and readiness endpoints

- Commerce readiness: https://ordexa-commerce.onrender.com/api/v1/ready
- Agent readiness: https://ordexa-agent.onrender.com/api/v1/assistant/ready

The frontend communicates with the Commerce and Agent APIs over HTTPS.

## Key Features

- **Conversational restaurant discovery:** Search restaurants with database-side filters and stable, paginated results.
- **Menu exploration:** Retrieve restaurant menus and dish information.
- **Cart management:** Add, inspect, update and remove cart items.
- **Order preview:** Validate cart contents and preview an order before checkout.
- **Explicit checkout approval:** Require a valid confirmation before placing an order.
- **Order tracking:** Retrieve the status of placed orders.
- **Demo simulator:** Order status advancement is disabled by default, disabled
  unconditionally in production mode, and never exposed as an MCP/Agent tool.
- **Order cancellation:** Preview and explicitly confirm cancellation using a server-side, expiring, single-use token.
- **AI agent orchestration:** Interpret user requests and select appropriate MCP tools.
- **User isolation:** Scope user-specific profiles, carts and orders to authenticated identities.
- **Dietary and allergen constraints:** Apply commerce-side validation rather than relying only on model instructions.

## Architecture

```mermaid
flowchart TD
    U[User] --> F[React + Vite Frontend]
    F --> C[Commerce API - FastAPI]
    F --> A[Agent API - FastAPI]
    A --> G[Gemini-powered Agent]
    G --> M[MCP Client]
    M --> S[MCP Server - stdio subprocess]
    S --> C
    C --> DB[(TiDB Cloud)]
    A --> CP[(Neon PostgreSQL Checkpoints)]
```

### Main components

**1. Frontend**

React and Vite provide the conversational interface and supporting cart and order views. The frontend communicates with the backend APIs over HTTPS.

**2. Commerce API**

The FastAPI Commerce service handles authentication, user profiles, restaurant and menu data, cart operations, order previews, checkout approval, order placement, tracking and cancellation.

Commerce is the authoritative layer for business validation and persistence.

**3. Agent API**

The FastAPI Agent service interprets natural-language requests, coordinates model responses, manages conversation execution and invokes MCP tools.

**4. MCP integration**

The Agent launches its MCP server as a request-scoped stdio subprocess. Separately, `render.yaml` configures `ordexa-mcp` to run the same server using Streamable HTTP for remote MCP clients. Its MCP endpoint is `/mcp`, protected by Commerce-compatible user bearer tokens; `/health/ready` checks Commerce readiness. The remote service hostname is assigned by Render and must be entered into its `ORDEXA_MCP_ALLOWED_HOSTS` setting after service creation.

**5. Persistence**

- TiDB Cloud MySQL-compatible database: Commerce users, profiles, carts and orders.
- Neon PostgreSQL: Agent conversation checkpoints.

See [ARCHITECTURE.md](ARCHITECTURE.md) for further architecture details and design decisions.

## MCP Tools

Ordexa implements ten commerce operations as typed MCP tools.

| Tool | Purpose |
|---|---|
| `search_restaurants` | Find restaurants using supported filters |
| `get_menu` | Retrieve a restaurant's menu |
| `add_to_cart` | Add an item to the authenticated user's cart |
| `view_cart` | Inspect the current cart |
| `remove_from_cart` | Remove an item or quantity from the cart |
| `preview_order` | Validate and preview an order |
| `place_order` | Place an order using valid confirmation |
| `track_order` | Retrieve order status |
| `preview_cancellation` | Preview an eligible cancellation and create a confirmation token |
| `confirm_cancellation` | Cancel using the exact preview token after explicit approval |

The Agent and authenticated remote MCP clients can invoke these tools. Commerce validates operations and enforces the relevant business constraints.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend APIs | Python, FastAPI |
| AI | Gemini, agent orchestration |
| Tool integration | Model Context Protocol (MCP) |
| Commerce persistence | TiDB Cloud, MySQL-compatible database |
| Agent checkpoints | Neon PostgreSQL |
| Backend testing | Pytest |
| Frontend testing | JavaScript test tooling |
| Frontend hosting | Vercel |
| Backend hosting | Render |
| Version control | Git, GitHub |

## Security and Business Rules

- Authentication and authorization are enforced by backend services.
- User-specific resources are scoped to the authenticated user.
- Commerce validates cart and order operations.
- Order placement requires the valid preview and confirmation workflow.
- The Agent's prompt is not the security boundary.
- Restaurant descriptions and menu content are treated as untrusted data.
- Missing or unknown allergen information is not treated as confirmed absence of allergens.
- Ambiguous requests should be clarified rather than guessed.
- Model-generated instructions cannot override Commerce-side validation.
- The order simulator requires an explicit non-production opt-in and a server
  configured allowlist of user IDs; ordinary customers cannot advance orders.

For a local, non-production demo only, set `ORDER_SIMULATOR_ENABLED=true` and
`ORDER_SIMULATOR_USER_IDS` to a comma-separated list of registered demo user
IDs in the Commerce service environment. The feature remains disabled in
`ORDEXA_ENVIRONMENT=production` regardless of those settings. Keep the Render
Commerce setting `ORDER_SIMULATOR_ENABLED=false`; do not add customer IDs to a
production allowlist.

## Local Development

### Prerequisites

- Python 3.11
- Node.js and npm
- Git
- A configured local environment
- A Gemini API key for live Agent model functionality

### Clone the repository

```bash
git clone https://github.com/vinut-hna-coder-6057/ordexa.git
cd ordexa
```

### Backend setup

The backend is located in `backend/`.

Install the dependencies using the repository's dependency files and configure the required environment variables using the relevant `.env.example` files.

The Agent client and MCP server require separate Python environments: `langchain-mcp-adapters` constrains the Agent environment to MCP SDK 1.x, while the MCP server uses SDK 2.4.0. Create the server environment from `backend/` so `agent_api.service` selects it for the stdio subprocess:

```powershell
.venv\Scripts\python.exe -m venv .venv-mcp
.venv-mcp\Scripts\python.exe -m pip install -r mcp_server/requirements.txt
```

On Linux, use `.venv/bin/python -m venv .venv-mcp` and `.venv-mcp/bin/python -m pip install -r mcp_server/requirements.txt`. Run the server directly with the MCP environment's interpreter when testing it locally. Render's Agent build creates and installs this same separate `.venv-mcp` environment.

Do not commit `.env` files or expose API keys, database credentials or JWT secrets.

The local development ports documented for this project are:

| Service | Local URL |
|---|---|
| Commerce API | http://127.0.0.1:8002 |
| Agent API | http://127.0.0.1:8003 |
| Frontend | http://127.0.0.1:5174 |

Use the actual startup commands and environment configuration from the backend and frontend project files.

The isolated evaluation environment uses separate ports and a dedicated database. Do not run evaluation against the normal development database.

### Frontend setup

```bash
cd frontend
npm ci
npm run dev
```

The local frontend development URL is `http://127.0.0.1:5174`.

## Environment Configuration

Environment variable names are documented below. Actual values must be supplied through local environment configuration or the relevant hosting platform's secret manager.

| Variable | Purpose |
|---|---|
| `ORDEXA_ENVIRONMENT` | Application environment |
| `ORDEXA_DATABASE_URL` | Commerce database connection |
| `ORDEXA_MYSQL_CA_CERT` | MySQL-compatible database CA certificate |
| `ORDEXA_CHECKPOINT_DATABASE_URL` | Agent Neon PostgreSQL checkpoint connection |
| `ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL` | Controlled checkpoint schema setup connection |
| `ORDEXA_CHECKPOINT_DB_PATH` | Optional local SQLite checkpoint path |
| `ORDEXA_JWT_SECRET` | JWT signing secret |
| `GEMINI_API_KEY` | Gemini API credential |
| `GOOGLE_API_KEY` | Alternative Gemini credential name |
| `GEMINI_MODEL` | Optional model override |
| `ORDEXA_CORS_ORIGINS` | Allowed browser origins |
| `ORDEXA_API_BASE_URL` | Commerce URL used by Agent |
| `ORDEXA_MCP_PYTHON` | Optional MCP Python interpreter override |
| `LANGGRAPH_STRICT_MSGPACK` | Strict checkpoint deserialization setting |
| `ORDEXA_ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime |
| `ORDEXA_ETA_ROAD_DISTANCE_FACTOR` | ETA road-distance configuration |
| `ORDEXA_ETA_AVERAGE_SPEED_KMH` | ETA average-speed configuration |
| `ORDEXA_EVAL_TOKEN_RATE_LIMIT` | Evaluation-token request limit |
| `ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS` | Evaluation-token rate-limit window |

The repository includes environment example files. Review them before local setup and supply the required values privately.

Never put real secrets in this README, GitHub commits, screenshots or issue reports.


## Evaluator Test Login

Use the following demo account to access the live application:

- **Email:** demouser@gmail.com
- **Password:** Demo@123
- **Account type:** Demo User

These credentials are provided for evaluation purposes.

## Production Deployment

Ordexa uses separate hosting services for the frontend, Commerce API, Agent API and remote MCP server.

### Deployment architecture

| Component | Hosting | Configuration |
|---|---|---|
| Frontend | Vercel | Root: `frontend`, output: `dist` |
| Commerce API | Render | FastAPI Web Service |
| Agent API | Render | FastAPI Web Service; its MCP subprocess remains stdio |
| Remote MCP | Render | Streamable HTTP MCP Web Service at `/mcp` |
| Commerce database | TiDB Cloud | MySQL-compatible persistence |
| Agent checkpoints | Neon PostgreSQL | LangGraph checkpoint persistence |

### Vercel frontend

Configure the Vercel project with:

- Root directory: `frontend`
- Install command: `npm ci`
- Build command: `npm run build`
- Output directory: `dist`

Set:

- `VITE_COMMERCE_API_URL`
- `VITE_AGENT_API_URL`

Both variables should contain the corresponding public HTTPS API URLs. These are public frontend configuration values, not secrets.

### Render Commerce API

The Commerce service uses the backend directory and starts with:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Readiness endpoint:

`/api/v1/ready`

### Render Agent API

The Agent service starts with:

```bash
uvicorn agent_api.main:app --host 0.0.0.0 --port $PORT
```

Readiness endpoint:

`/api/v1/assistant/ready`

The Agent uses the Commerce service through its public HTTPS URL and launches the MCP server using stdio.

### Render Remote MCP

`render.yaml` defines a separate `ordexa-mcp` Web Service. It installs both backend and MCP requirements in the same Python environment and starts `python mcp_server/server.py` with `ORDEXA_MCP_TRANSPORT=streamable-http`.

- MCP endpoint: `https://<Render-assigned-ordexa-mcp-host>/mcp`
- Readiness endpoint: `https://<Render-assigned-ordexa-mcp-host>/health/ready`
- Authentication: `Authorization: Bearer <Commerce-issued user access token>`
- Commerce URL and JWT secret are referenced from `ordexa-commerce` in the Render blueprint. The secret value is not copied into this repository.
- `ORDEXA_CORS_ORIGINS` is referenced from Commerce to preserve the configured exact browser-origin allowlist.
- After Render assigns the MCP hostname, set `ORDEXA_MCP_ALLOWED_HOSTS` in that service's dashboard to the exact hostname (host only, without scheme or path). Keep the configured exact-host validation enabled.

This service is independent of the Agent's stdio subprocess. Deploying the remote service does not change the Agent transport. The configured service is not considered live until Render deploys it and the readiness and authenticated MCP discovery checks succeed.

### Database configuration

**TiDB Cloud**

Commerce uses TiDB Cloud for persistent user and commerce data. Configure the database URL and CA certificate through Render's secret configuration.

**Neon PostgreSQL**

Agent conversation checkpoints use Neon PostgreSQL. Runtime should use the configured pooled connection URL with certificate verification.

Checkpoint schema setup is a controlled operation, not an application-startup migration.

Commerce migrations are not run automatically by Render or during application
startup. Before deploying a Commerce release that requires a new schema revision,
take a verified database backup and run `python -m alembic upgrade head` once
from the `backend` directory in an environment configured with the same TiDB URL
and CA certificate as Commerce. Use a single migration runner; do not run the
migration concurrently from multiple application instances. Commerce readiness
requires the database revision to exactly match the running code's Alembic head:
the old version becomes unready after the migration, and the new version is
unready before it. Coordinate the one-off migration and code rollout in a
controlled maintenance/cutover window; zero-downtime behavior is not established.
For migration `0007`, validate the procedure against a TiDB-compatible staging
database first; the repository's SQLite migration tests do not certify TiDB
behavior.

### Deployment order

When deploying changes involving the Commerce filter acknowledgement contract:

1. Deploy Commerce first.
2. Verify Commerce readiness.
3. Verify that filtered search responses return the expected `filters_applied` acknowledgement.
4. Deploy Agent second.
5. Verify Agent readiness.
6. Test restaurant search through the Agent.
7. Verify the frontend and complete user journey.

The updated Agent intentionally fails closed if Commerce does not acknowledge requested filters. Do not bypass this validation.

If rollback is necessary, restore Agent compatibility before rolling back Commerce.

### CORS

Configure both backend services to allow the exact production frontend origin:

`https://ordexa-gamma.vercel.app`

Do not use unrestricted wildcard origins for authenticated production APIs.

### Health verification

Commerce:

`https://ordexa-commerce.onrender.com/api/v1/ready`

Agent:

`https://ordexa-agent.onrender.com/api/v1/assistant/ready`

A successful readiness response is necessary but does not by itself verify the complete ordering journey.

## Testing

Backend tests:

```powershell
cd backend
python -m pytest -q
```

Frontend tests:

```powershell
cd frontend
npm test
```

Frontend production build:

```powershell
npm run build
```

Python compilation and dependency checks should also be performed using the configured backend and MCP environments.

See [TESTING_AND_EVALUATION.md](TESTING_AND_EVALUATION.md) for the documented test and evaluation results.

### Official evaluation status

The historical 40-intent integration evaluation recorded:

| Metric | Historical result |
|---|---:|
| Total intents | 40 |
| Passed | 0 |
| Failed | 13 |
| Unverified | 27 |

This is a historical evaluation result, not a claim about a new evaluation run. Local regression tests do not replace the official integration evaluation or prove live model behavior.

## Project Documentation

- [Architecture and design](ARCHITECTURE.md)
- [Project report](PROJECT_REPORT.md)
- [Testing and evaluation](TESTING_AND_EVALUATION.md)
- [Requirements](docs/requirements.md)
- [API notes](docs/api-notes.md)
- [AI usage log](docs/AI_USAGE.md)

## Demo and Walkthrough

The live frontend is available at:

https://ordexa-gamma.vercel.app/

Use the application's available registration or login flow to access the interface. No public test-user password is published in this repository. Do not assume or use undocumented credentials.

Add verified screenshots or a walkthrough recording here when available. Do not treat placeholder screenshots or unverified recordings as actual demo assets.

## Known Limitations

- The historical official evaluation result remains 0 passed, 13 failed and 27 unverified.
- Linux/Render subprocess lifecycle and resource behavior require environment-specific verification.
- Model behavior must be evaluated through the official integration workflow.
- Render Free services may sleep after inactivity.
- A separate remotely hosted MCP service is not part of the current Agent architecture.
- The application should be tested with synthetic accounts and controlled destinations before production-ordering workflows are exercised.

## Security

- Never commit `.env` files, API keys, passwords, database credentials or JWT secrets.
- Use synthetic accounts for testing.
- Do not use real payment information.
- Do not claim an order was placed unless Commerce confirms successful placement.
- Preserve the preview and explicit confirmation workflow.

## Project Status

Ordexa has a deployed Vercel frontend, Render Commerce API and Render Agent API, with TiDB Cloud and Neon PostgreSQL persistence.

The repository documents the current deployment architecture and MCP integration.
