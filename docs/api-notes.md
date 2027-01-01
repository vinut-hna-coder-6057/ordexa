# Ordexa — API Documentation

## 1. Overview

Ordexa uses separate Commerce and Agent FastAPI services plus an MCP ASGI service:

- **Commerce API:** Authentication, user profiles, restaurants, dishes, carts and orders.
- **Agent API:** AI conversations, streaming responses and assistant health checks.
- **Remote MCP:** The ten commerce tools over authenticated Streamable HTTP, separate from the Agent's stdio MCP subprocess.

Base URLs:

| Service | Production URL |
|---|---|
| Commerce API | `https://ordexa-commerce.onrender.com` |
| Agent API | `https://ordexa-agent.onrender.com` |
| Remote MCP | Render-assigned hostname; endpoint path `/mcp` |

Authenticated endpoints use:

`Authorization: Bearer <access_token>`

## 2. Commerce API

Base path: `/api/v1`

### Health

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check Commerce API health |
| GET | `/ready` | Check database connectivity and migration readiness |

Commerce migrations are not applied automatically at startup or by the Render
blueprint. Run `python -m alembic upgrade head` once from `backend` using the
Commerce database configuration before deploying code that needs a new revision.
Do not run the migration concurrently from multiple service instances. Readiness
requires the database revision to match the running code's Alembic head; the old
code is unready after migration and the new code is unready before migration.
Coordinate both steps in a controlled maintenance/cutover window. Back up and
rehearse changes against TiDB-compatible staging; local SQLite migration tests
do not establish TiDB compatibility.

### Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Register a user and create an access token |
| POST | `/auth/login` | Authenticate a user and return an access token |

### User Profile

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/users/me` | Retrieve the authenticated user's profile |
| PATCH | `/users/me` | Update profile information |

### Restaurants

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/restaurants` | Search and list restaurants |
| GET | `/restaurants/{restaurant_id}` | Retrieve restaurant details |
| GET | `/restaurants/{restaurant_id}/menu` | Retrieve a restaurant's menu |

Restaurant search supports optional `city`, `cuisine`, `is_open`, `min_rating`
(0–5), and `max_price_band` (1–4) filters. All supplied filters are combined
with AND semantics. Pagination uses `limit` (default 20, maximum 100) and
`offset` (default 0); results are ordered by restaurant ID. The response
includes `results`, `total`, `limit`, `offset`, `page`, and `total_pages`.
Filtering, total counting, ordering, and pagination run in the Commerce
database query. The MCP `search_restaurants` tool forwards filters and the
requested page in a single Commerce request; it does not fetch later pages
automatically. Use `offset` to request another page.

### Dishes

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/dishes` | Search dishes using dietary and other filters |
| GET | `/dishes/{dish_id}` | Retrieve dish details |

Dish filters include city, vegetarian type, maximum price, Jain-friendly status, spice level and excluded allergens.

### Cart

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/cart` | Retrieve the current user's cart |
| POST | `/cart/items` | Add a dish to the cart |
| PATCH | `/cart/items/{dish_id}` | Update a cart item's quantity |
| DELETE | `/cart/items/{dish_id}` | Remove a dish from the cart |
| DELETE | `/cart` | Clear the cart |

### Orders

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/orders` | List the authenticated user's orders |
| POST | `/orders/preview` | Generate an order preview |
| POST | `/orders/approval` | Approve an order preview |
| POST | `/orders/acknowledgement` | Record required order acknowledgement |
| POST | `/orders` | Place an approved order |
| GET | `/orders/{order_id}` | Retrieve order details and status |
| POST | `/orders/{order_id}/cancellation-preview` | Create a server-side cancellation preview and confirmation token |
| POST | `/orders/{order_id}/cancellation-confirmation` | Consume the token and cancel only if ownership and status are still valid |
| POST | `/orders/{order_id}/advance` | Demo-only status advancement; disabled by default and unavailable in production |

The simulator is not exposed as an MCP/Agent tool. In a non-production demo,
Commerce must be configured with `ORDER_SIMULATOR_ENABLED=true` and a
comma-separated `ORDER_SIMULATOR_USER_IDS` server-side allowlist. Access is
checked against the authenticated account ID, then the existing order-owner
check is applied. Production mode forces the simulator off, even if the flag
is accidentally set to `true`. Tracking (`GET /orders/{order_id}`) remains
read-only and available to authenticated owners.

### Evaluation

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/eval/token` | Issue a rate-limited evaluation access token |

## 3. Agent API

Base path: `/api/v1/assistant`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check Agent API and dependency health |
| GET | `/ready` | Check Agent readiness and Commerce connectivity |
| GET | `/live` | Check whether the Agent process is alive |
| POST | `/chat` | Submit a conversational assistant request |
| POST | `/chat/stream` | Stream assistant responses and tool activity using Server-Sent Events (SSE) |

Chat requests use an authenticated user context and include a message and session ID.

## 4. MCP Tools

The Agent uses typed MCP tools to interact with Commerce functionality.

| MCP Tool | Commerce API operation |
|---|---|
| `search_restaurants` | `GET /api/v1/restaurants` |
| `get_menu` | `GET /api/v1/restaurants/{restaurant_id}/menu` |
| `add_to_cart` | `POST /api/v1/cart/items` |
| `view_cart` | `GET /api/v1/cart` |
| `remove_from_cart` | `PATCH /api/v1/cart/items/{dish_id}` or `DELETE /api/v1/cart/items/{dish_id}` |
| `preview_order` | `POST /api/v1/orders/preview` |
| `place_order` | `POST /api/v1/orders` |
| `track_order` | `GET /api/v1/orders/{order_id}` |
| `preview_cancellation` | `POST /api/v1/orders/{order_id}/cancellation-preview` |
| `confirm_cancellation` | `POST /api/v1/orders/{order_id}/cancellation-confirmation` |

The Agent uses the MCP server as a request-scoped stdio subprocess; this transport is unchanged. A separate Render service named `ordexa-mcp` runs the same implementation over Streamable HTTP for remote MCP clients. The MCP endpoint is `/mcp` (also accepts `/mcp/`) and requires `Authorization: Bearer <Commerce-issued user access token>`. The server validates the JWT and forwards that request's token to Commerce, which resolves the user and enforces cart/order ownership.

The remote service readiness path is `/health/ready`; it returns ready only when Commerce `/api/v1/ready` reports ready. The Render service uses `ORDEXA_MCP_TRANSPORT=streamable-http`, `ORDEXA_ENVIRONMENT=production`, and `ORDEXA_API_BASE_URL`, `ORDEXA_JWT_SECRET`, and `ORDEXA_CORS_ORIGINS` references to the Commerce service. `ORDEXA_MCP_ALLOWED_HOSTS` must contain the exact Render-assigned MCP hostname. After Render assigns that hostname, enter it in the MCP service's environment settings without scheme or path. Do not configure a shared static access token for remote users.

## 5. Authentication and Checkout

- Registration and login return a bearer access token.
- Protected Commerce and Agent operations use authenticated user context.
- User-specific operations are scoped to the authenticated account.
- Checkout follows preview, approval and acknowledgement workflows.
- Order placement requires explicit confirmation and server-side validation.
- Cancellation uses a preview followed by explicit confirmation. The persistent
  confirmation is user-owned, expires after `CANCELLATION_CONFIRMATION_TTL_SECONDS`
  (300 seconds by default), is single-use, and is invalidated by status changes.

## 6. API Communication Flow

1. The frontend sends authentication and direct commerce requests to the Commerce API.
2. Assistant conversations are submitted to the Agent API.
3. The Agent uses Gemini to interpret requests and select MCP tools.
4. MCP tools call the relevant Commerce API endpoints.
5. Commerce validates operations and returns results.
6. The Agent returns its response to the frontend.
