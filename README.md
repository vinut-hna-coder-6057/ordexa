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
  `remove_from_cart`     Remove an item or quantity from the cart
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
and Agent require an explicit shared database URL. SQLite remains supported
for local development and isolated tests; a MySQL-compatible TiDB Cloud Starter
instance can back the Render deployment. MySQL URLs use PyMySQL and fail closed
unless `ORDEXA_MYSQL_CA_CERT` points to a readable CA bundle for certificate
and hostname verification.

| Variable | Purpose |
| --- | --- |
| `ORDEXA_ENVIRONMENT` | Set to `production` to enable strict startup validation. |
| `ORDEXA_DATABASE_URL` | Same URL on Commerce and Agent. For TiDB Cloud Starter, use the host and port 4000 from its Connect dialog, its instance-prefixed username, and the chosen database name. `mysql://` and `mysql+pymysql://` are accepted and normalized to PyMySQL. |
| `ORDEXA_MYSQL_CA_CERT` | Absolute path to the TiDB Cloud CA root PEM or trusted system CA bundle. Connections always verify both the certificate chain and hostname. |
| `ORDEXA_CHECKPOINT_DATABASE_URL` | Agent-only Neon PostgreSQL URL for LangGraph checkpoints. Require `sslmode=verify-full`; use Neon's pooled endpoint for runtime. It is separate from TiDB's `ORDEXA_DATABASE_URL`. |
| `ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL` | Direct Neon PostgreSQL URL used only by the controlled checkpoint-schema setup command. Require `sslmode=verify-full`; do not use it for Agent runtime. |
| `ORDEXA_CHECKPOINT_DB_PATH` | Optional local/evaluation SQLite checkpoint path. Production Agent ignores this and requires `ORDEXA_CHECKPOINT_DATABASE_URL`. |
| `LANGGRAPH_STRICT_MSGPACK` | Set to `true` for strict checkpoint deserialization in deployed services. |
| `ORDEXA_JWT_SECRET` | Existing high-entropy signing secret, at least 32 characters; inject through the deployment secret store. |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Gemini credential; inject through the deployment secret store. |
| `ORDEXA_CORS_ORIGINS` | Comma-separated exact HTTPS browser origins. |
| `ORDEXA_API_BASE_URL` | Commerce URL reachable by Agent and its local stdio MCP subprocess. Render Free uses Commerce's public hostname over HTTPS. |
| `ORDEXA_MCP_PYTHON` | Optional MCP interpreter override. Render's Agent build creates `.venv-mcp/bin/python`; Windows development selects `.venv-mcp/Scripts/python.exe`. |
| `GEMINI_MODEL` | Optional model name; defaults to the configured project model. |
| `ORDEXA_ACCESS_TOKEN_EXPIRE_MINUTES` | Optional Commerce bearer-token lifetime in minutes. |
| `ORDEXA_ETA_ROAD_DISTANCE_FACTOR` | Optional ETA road-distance multiplier. |
| `ORDEXA_ETA_AVERAGE_SPEED_KMH` | Optional ETA average travel-speed assumption. |
| `ORDEXA_EVAL_TOKEN_RATE_LIMIT` | Maximum evaluation-token requests per source IP per window; default `60`. |
| `ORDEXA_EVAL_TOKEN_RATE_WINDOW_SECONDS` | Fixed-window duration in seconds; default `60`. |

### Render services

The root `render.yaml` defines two Render Free Web Services. Both use the
`backend` root directory and Python 3.11.11. Commerce installs
`requirements.txt`, starts with
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and checks
`/api/v1/ready`. Agent installs
`agent/requirements.txt -r mcp_server/requirements.txt`, starts with
`uvicorn agent_api.main:app --host 0.0.0.0 --port $PORT`, and checks
`/api/v1/assistant/ready`. Render Free has an ephemeral filesystem and cannot
attach persistent disks; checkpoints therefore use Neon PostgreSQL.

Render references Commerce's TiDB URL, JWT secret, and CORS allowlist from the
Agent service so those values cannot drift independently. Agent's
`ORDEXA_API_BASE_URL` comes from Commerce's `RENDER_EXTERNAL_HOSTNAME` and is
normalized to HTTPS. Free services cannot receive private network traffic, so Agent and its
MCP subprocess call Commerce through its public HTTPS URL.

Agent uses MCP over stdio as a subprocess in the Agent service, using the same
portable Python interpreter as the API. A separate MCP Render service is not
needed for this architecture. The remote Streamable HTTP mode remains available
for other clients but is not the Agent transport.

Agent checkpoints are stored in Neon PostgreSQL using LangGraph's official
`AsyncPostgresSaver`. Commerce user, cart, order, and rate-limit data remains
in TiDB Cloud MySQL. Set Agent's `ORDEXA_CHECKPOINT_DATABASE_URL` to the Neon
pooled URL with `sslmode=verify-full`; do not reuse `ORDEXA_DATABASE_URL`.
The runtime does not create or migrate checkpoint tables. Before deploying
Agent, run the controlled schema setup command below from an environment with
`ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL` set to Neon's direct URL. The setup
includes concurrent index creation, so it must not use Neon's transaction-mode
pooler.

Existing SQLite conversation checkpoints are not migrated. Conversations from
the old SQLite checkpoint file will not be available in the production Neon
store after cutover; users start new production sessions.

Upload the TiDB Cloud CA root PEM (ISRG Root X1 for Starter's public endpoint)
as a Render secret file named `tidb-ca.pem`
for both API services. The Blueprint sets
`ORDEXA_MYSQL_CA_CERT=/etc/secrets/tidb-ca.pem`. Fill each `sync: false`
variable in the Render dashboard; do not add credentials to this repository.
Set `ORDEXA_CORS_ORIGINS` to the exact Vercel production origin on both APIs.
Add the Render outbound addresses to the TiDB Cloud IP access list. Do not
expose the database to unrestricted public sources.

Environment checklist by service:

| Service | Required configuration |
| --- | --- |
| Commerce API | Render `PORT`; `PYTHON_VERSION`; `ORDEXA_ENVIRONMENT=production`; dashboard-provided `ORDEXA_DATABASE_URL`, `ORDEXA_JWT_SECRET`, and `ORDEXA_CORS_ORIGINS`; secret file `tidb-ca.pem` with `ORDEXA_MYSQL_CA_CERT=/etc/secrets/tidb-ca.pem`. |
| Agent API | Render `PORT`; `PYTHON_VERSION`; `ORDEXA_ENVIRONMENT=production`; `ORDEXA_DATABASE_URL`, `ORDEXA_JWT_SECRET`, and `ORDEXA_CORS_ORIGINS` referenced from Commerce; `ORDEXA_API_BASE_URL` referenced from Commerce `RENDER_EXTERNAL_HOSTNAME`; `ORDEXA_CHECKPOINT_DATABASE_URL` from Neon; `LANGGRAPH_STRICT_MSGPACK=true`; the same `tidb-ca.pem` path; dashboard-provided `GEMINI_API_KEY`. |
| Vercel frontend | `VITE_COMMERCE_API_URL` and `VITE_AGENT_API_URL`, both public HTTPS URLs; root `frontend`; output `dist`. |

`GEMINI_MODEL` and `ORDEXA_MCP_PYTHON` are optional Agent overrides. The API
token expiration and ETA parameters use their code defaults unless explicitly
configured. Do not set `ORDEXA_MCP_TRANSPORT` for the Agent's local stdio
subprocess architecture.

To initialize or advance the checkpoint schema, inject Neon's direct
connection URL as `ORDEXA_CHECKPOINT_DATABASE_DIRECT_URL` in a controlled
environment and run from `backend`:

```powershell
python -m agent_api.setup_checkpoint_schema
```

This explicit command is not run by application startup. Use a dedicated
Neon database and role for checkpoint tables. Do not put either Neon URL in a
command-line argument or print it in logs.

Vercel uses project root `frontend`, install command `npm ci`, build command
`npm run build`, and output directory `dist`. Set `VITE_COMMERCE_API_URL` and
`VITE_AGENT_API_URL` to the public HTTPS service URLs. Builds reject missing,
HTTP, loopback, credential-bearing, and reserved or obvious placeholder URLs.
Those values are public build-time configuration, not secrets. Set the exact
Vercel origin (scheme and hostname only) in Commerce's
`ORDEXA_CORS_ORIGINS`; Render references that same value for Agent.

### Database release and migrations

Application startup never applies migrations. Before the first production
deployment and each release that changes the schema, verify a TiDB Cloud backup,
review the migration diff, and test the upgrade against an isolated TiDB/MySQL
instance. Apply the migration from a controlled environment that has the
production `ORDEXA_DATABASE_URL` and `ORDEXA_MYSQL_CA_CERT` configured and can
read the CA file; do not put either secret in command arguments or logs. Run
from the `backend` root:

```sh
python -m alembic -c alembic.ini upgrade head
```

For TiDB Cloud Starter, check `SELECT @@GLOBAL.tidb_enable_check_constraint;`
before migration 0002. TiDB documents this global variable as OFF by default;
the order-status `CHECK` is only enforced when it is ON. Enable it through the
TiDB administrator/configuration path before migration if it is not already ON,
then verify it. Do not assume the application DB user can change this global
setting. The API also validates status transitions, but that does not replace
the database constraint. After migration, deploy the API code and verify
`/api/v1/ready` returns ready before routing traffic. Render's Blueprint does
not run migrations automatically.

TiDB Cloud Starter can close idle connections after five minutes, so SQLAlchemy
uses `pool_pre_ping` and a 300-second recycle interval. The migration
`0004_secure_order_approval` intentionally has a forward-only downgrade; use a
database restore or a new forward migration for recovery, not an assumed
automatic downgrade. Never run this release command against the local Commerce
or evaluation databases.

Alembic and Commerce resolve the same configured URL and verified TLS options.
Commerce `/api/v1/ready` checks database connectivity and migration head;
`/api/v1/health` is liveness only. Agent `/api/v1/assistant/live` is liveness,
while `/api/v1/assistant/ready` requires the checkpoint store, Agent
initialization, and a ready Commerce `/api/v1/ready` response in production.
Keep API service ports behind platform ingress and expose only the frontend
origin in CORS.

After deployment, check both readiness URLs before opening the frontend:

```powershell
Invoke-RestMethod https://<commerce-service>.onrender.com/api/v1/ready
Invoke-RestMethod https://<agent-service>.onrender.com/api/v1/assistant/ready
```

Then smoke-test registration/login, profile retrieval and preference update,
restaurant search, menu retrieval, cart add/update/remove, order preview,
checkout approval and acknowledgement, placement, tracking, and cancellation
using a synthetic account and a controlled test destination. Confirm the
browser's Commerce and Agent requests succeed under the configured exact CORS
origin. Do not use a real delivery order for this smoke test.

Evaluation-token rate limits use the migrated
`evaluation_token_rate_limits` table in Commerce. SQLite and MySQL each use an
atomic dialect-specific upsert so quota is shared across processes. The limiter
applies only to `POST /api/eval/token`; it does not limit login or unrelated
Commerce/Agent routes. It stores an HMAC of the source IP and does not trust
client-supplied forwarded headers. Behind a proxy, requests are keyed by the
address the application sees.

### Frontend

Start the frontend using the package scripts defined in the `frontend`
directory. The local development URL used during testing is
`http://127.0.0.1:5174`.

## Testing

Run backend and frontend verification from PowerShell:

```powershell
Set-Location C:\Users\vinut\ordexa\backend
.\.venv-agent\Scripts\python.exe -m pytest -q
.\.venv-agent\Scripts\python.exe -m pip check
git -C .. diff --check
Set-Location ..\frontend
npm test
# Set both VITE_*_API_URL values to the deployed HTTPS API URLs first.
npm run build
```

Also check the MCP virtual environment with
`backend/.venv-mcp/Scripts/python.exe -m pip check` on Windows. A MySQL offline
migration compile does not establish a real server or TLS connection; validate
against an isolated MySQL instance before the production release.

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
