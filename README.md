# Ordexa --- Twiggy Genie

> **Competition project:** Twiggy Genie --- order food from an AI
> assistant over MCP\
> **Status:** Implementation and pre-evaluation verification completed;
> official 40-intent integration evaluation pending.

Ordexa is a conversational food-ordering application that connects a
natural-language AI assistant to food-commerce capabilities through the
Model Context Protocol (MCP). A user can discover restaurants, inspect
menus, manage a cart, preview an order, explicitly approve placement,
and track or cancel an order.

## Project goals

-   Make food discovery and ordering accessible through natural
    language.
-   Expose commerce operations as typed MCP tools.
-   Enforce user-specific profile, dietary, allergen, budget, and
    order-approval rules in the commerce layer.
-   Keep each user's profile, cart, and orders isolated.
-   Require an explicit preview and confirmation before placing an
    order.

## Architecture

``` text
User
 |
 v
Genie Web Frontend
 |
 v
Agent API (FastAPI)
 |
 v
Gemini-powered Agent
 |
 v
MCP Client
 |
 v
Twiggy MCP Tools
 |
 v
Twiggy Commerce API
 |
 +--> Restaurant and dish catalogue
 +--> User profile and constraints
 +--> Cart and order services
 +--> Order lifecycle simulator
```

The Agent communicates with Commerce through MCP tools. Commerce remains
the authoritative layer for validating operations and enforcing business
constraints.

## Main components

### 1. Twiggy Commerce API

Responsible for authentication, user profiles, restaurant and menu data,
carts, order previews, order placement, order tracking, and
cancellation.

### 2. Twiggy MCP integration

Exposes commerce operations as typed tools. The Agent uses these tools
rather than directly modifying commerce data.

### 3. Genie Agent

Interprets natural-language requests, asks follow-up questions when
required, calls the appropriate MCP tools, and communicates the results
to the user.

### 4. Web frontend

Provides the chat experience and supporting cart and order views.

## MCP tool surface

The project implements the following commerce operations:

  Tool                   Purpose
  ---------------------- ------------------------------------------------
  `search_restaurants`   Find restaurants using supported filters
  `get_menu`             Retrieve a restaurant's menu
  `add_to_cart`          Add an item to the authenticated user's cart
  `view_cart`            Inspect the current cart
  `preview_order`        Validate and preview an order before placement
  `place_order`          Place an order using a valid confirmation
  `track_order`          Retrieve order status
  `cancel_order`         Request cancellation where permitted

## Safety and business rules

-   Commerce validates important restrictions; the Agent's prompt is not
    the security boundary.
-   User data and commerce resources are scoped to the authenticated
    user.
-   Order placement requires a valid preview/confirmation flow.
-   The application distinguishes missing or unknown allergen
    information from a confirmed absence of listed allergens.
-   The Agent should clarify ambiguous requests instead of guessing
    important order details.
-   Prompt instructions cannot override Commerce-side validation.

## Local development

The repository is organized into `backend` and `frontend` directories.

### Backend

Use the project's configured Python virtual environment and install
dependencies according to the repository's dependency files. Configure
required environment variables locally. **Do not commit `.env` files or
paste secrets into issue trackers or documentation.**

The standard local development ports used in this project are:

-   Commerce API: `http://127.0.0.1:8002`
-   Agent API: `http://127.0.0.1:8003`
-   Frontend: `http://127.0.0.1:5174`

The isolated evaluation environment uses separate ports and a dedicated
SQLite database. Do not point evaluation runs at the normal development
database.

## Production persistence and deployment

Production mode is selected with `ORDEXA_ENVIRONMENT=production`. Commerce
and Agent startup then require explicit, absolute, file-backed SQLite paths;
they fail startup instead of falling back to repository-local or temporary
storage.

| Variable | Purpose |
| --- | --- |
| `ORDEXA_ENVIRONMENT` | Set to `production` to enable strict startup validation. |
| `ORDEXA_DATABASE_URL` | Absolute SQLite URL shared by Commerce and Agent, e.g. `sqlite:////var/lib/ordexa/commerce.sqlite3`. |
| `ORDEXA_CHECKPOINT_DB_PATH` | Absolute Agent checkpoint file, e.g. `/var/lib/ordexa/agent-checkpoints.sqlite3`. |
| `ORDEXA_JWT_SECRET` | Existing high-entropy signing secret, at least 32 characters; inject through the deployment secret store. |
| `GEMINI_API_KEY` | Gemini credential; inject through the deployment secret store. |
| `ORDEXA_CORS_ORIGINS` | Comma-separated exact HTTPS browser origins. |
| `ORDEXA_API_BASE_URL` | Commerce URL reachable by the Agent and its stdio MCP subprocess. |
| `GEMINI_MODEL` | Optional model name; defaults to the configured project model. |
| `ORDEXA_ACCESS_TOKEN_EXPIRE_MINUTES` | Optional Commerce bearer-token lifetime in minutes. |
| `ORDEXA_MCP_TRANSPORT` | MCP transport selection; stdio is used by the Agent subprocess. |
| `ORDEXA_MCP_ALLOWED_HOSTS` | Exact host allowlist when exposing the remote Streamable HTTP MCP transport. |
| `ORDEXA_MCP_PORT` / `PORT` | Optional remote MCP listener port. |
| `ORDEXA_ETA_ROAD_DISTANCE_FACTOR` | Optional ETA road-distance multiplier. |
| `ORDEXA_ETA_AVERAGE_SPEED_KMH` | Optional ETA average travel-speed assumption. |
| `ORDEXA_EVAL_TOKEN_RATE_LIMIT` | Maximum evaluation-token requests per source IP per window; default `60`. |
| `ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS` | Fixed-window duration in seconds; default `60`. |

Mount a persistent **local filesystem** volume at `/var/lib/ordexa` for both
API services. Agent authentication reads Commerce user records, so Agent and
Commerce must resolve the same Commerce database file. Store the LangGraph
checkpoint file on the persistent volume too. Do not use an ephemeral
filesystem, container writable layer, temporary directory, or network
filesystem for SQLite. The service account must be able to create the parent
directories and read/write the files.

Ordexa retains SQLite. Run one Commerce replica and one Agent replica on a
single node with that local persistent volume available to both. Do not run
multiple independent replicas against the SQLite files; SQLite is not a
multi-replica database. This repository has no platform-specific deployment
manifest, so volume attachment, secret injection, process supervision, TLS,
and service-to-service networking remain platform-specific manual steps.

Run migrations from the backend directory in the Commerce deployment
environment, after configuring `ORDEXA_DATABASE_URL` to the mounted Commerce
file and before marking Commerce ready:

```powershell
Set-Location C:\Users\vinut\ordexa\backend
$env:ORDEXA_ENVIRONMENT = "production"
# Provide ORDEXA_DATABASE_URL through the platform configuration.
.\.venv-agent\Scripts\python.exe -m alembic -c alembic.ini upgrade head
```

Alembic and the Commerce API resolve the same configured URL. Commerce
`/api/v1/ready` requires a reachable database at migration head; `/api/v1/health`
is liveness only. Agent `/api/v1/assistant/live` is liveness, while
`/api/v1/assistant/ready` requires the checkpoint store and Agent initialization.
Keep service ports private behind platform ingress and expose only the frontend
origin in CORS.

Evaluation-token rate limits use the migrated
`evaluation_token_rate_limits` table in Commerce SQLite. Atomic upserts share
the quota across workers/processes on the same local database. The limiter
applies only to `POST /api/eval/token`; it does not limit login or unrelated
Commerce/Agent routes. It stores an HMAC of the source IP and does not trust
client-supplied forwarded headers. Behind a proxy, requests are keyed by the
address the application sees.

### Frontend

Start the frontend using the package scripts defined in the `frontend`
directory. The local development URL used during testing is
`http://127.0.0.1:5174`.

## Testing

Run verification from PowerShell:

```powershell
Set-Location C:\Users\vinut\ordexa\backend
.\.venv-agent\Scripts\python.exe -m pytest -q
.\.venv-agent\Scripts\python.exe -m py_compile app\config.py app\database.py app\main.py app\evaluation\token_rate_limit.py app\routers\evaluation.py agent_api\main.py migrations\env.py migrations\versions\0005_evaluation_token_rate_limit.py
.\.venv-agent\Scripts\python.exe -m pip check
git -C .. diff --check
Set-Location ..\frontend
npm test
npm run build
```

Migration tests use temporary SQLite files. Do not enable production mode for
tests unless every production path points to the intended mounted volume.

## Official evaluation

**Historical report:** `%TEMP%\ordexa-official-evaluation-run2-20261226.json`
records a complete integration run with **0 passed, 13 failed, and 27
unverified** of 40. It is preserved as historical evidence. Prompt-contract
unit tests do not replace this score or verify live Gemini behavior. The
failures included six clarification cases and seven allergen/alternative
cases. Agent prompt rules and deterministic regression tests cover those
patterns, but only a later live run can establish whether Gemini follows them.

The runner requires a new output path and refuses to overwrite an existing
report or partial report. Integration mode creates persistent synthetic
evaluation identities in the evaluation database. Review that database state
before running; the command does not reset it.

  Metric                  Result
  ----------------------- --------------------------------------
  Total intents           40
  Passed                  0 (historical)
  Failed                  13 (historical)
  Unverified              27 (historical)
  Success rate            0% (historical)
  Constraint violations   Preserved in report
  Average tool calls      Preserved in report
  Latency                 Preserved in report
  Model/API cost          Not measured by the runner

After manual live Gemini checks, start isolated Commerce on port 8102 and
Agent on port 8103 with evaluation mode, isolated database/checkpoint paths,
API base URL, and secrets in their process environments. Run:

```powershell
Set-Location C:\Users\vinut\ordexa\backend
$env:ORDEXA_EVALUATION_MODE = "true"
$env:ORDEXA_DATABASE_URL = "sqlite:///C:/Users/vinut/ordexa/backend/data/evaluation/ordexa_eval.sqlite3"
$env:ORDEXA_CHECKPOINT_DB_PATH = "C:\Users\vinut\ordexa\backend\data\evaluation\ordexa_eval_checkpoints.sqlite3"
$env:ORDEXA_API_BASE_URL = "http://127.0.0.1:8102"
# Before starting services, apply the pending migration to the isolated evaluation DB:
.\.venv-agent\Scripts\python.exe -m alembic -c alembic.ini upgrade head
$report = Join-Path $env:TEMP ("ordexa-official-evaluation-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".json")
.\.venv-agent\Scripts\python.exe -m app.evaluation.runner --dataset "C:\Users\vinut\Downloads\twiggy_genie_v1\intents.json" --mode integration --api http://127.0.0.1:8103 --commerce-api http://127.0.0.1:8102 --allow-evaluation-user-creation --output $report
```

Set the same valid `ORDEXA_JWT_SECRET` for Commerce and Agent and provide
`GEMINI_API_KEY` to Agent through the secret store or local root `.env`. Never
paste values into command transcripts. The runner checks isolated service
ports and storage configuration before creating identities.

## Security notes

-   Keep API keys, JWT secrets, database credentials, and `.env` files
    out of Git.
-   Use the dedicated evaluation database for official evaluation.
-   Do not use real customer payment information.
-   Do not claim that an order was placed unless Commerce confirms
    successful placement.

## Project status

Production persistence configuration and shared evaluation-token rate limiting
are implemented. A platform-specific deployment has not been configured or
performed. The historical official evaluation remains 0/40; regression tests
are not an improved competition score.
