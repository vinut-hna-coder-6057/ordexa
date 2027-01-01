# Ordexa — Architecture

## 1. System Overview

Ordexa follows a modular architecture consisting of a React frontend, separate Agent and Commerce APIs, MCP-based tool orchestration, and independent persistence layers.

## 2. Architecture Diagram

```mermaid
flowchart TD
    U[User] --> FE[React + Vite Frontend]
    FE --> AA[Agent API - FastAPI]
    FE --> CA[Commerce API - FastAPI]
    AA --> AI[Gemini]
    AA --> MCP[MCP Server - stdio subprocess]
    MCP --> CA
    RC[Remote MCP Client] --> RMCP[ordexa-mcp - Streamable HTTP]
    RMCP --> CA
    CA --> DB[(TiDB Cloud)]
    AA --> PG[(Neon PostgreSQL)]
```

## 3. Core Components

| Component | Responsibility |
|---|---|
| React + Vite | User interface, authentication, ordering and assistant interaction |
| Agent API | Conversation handling, Gemini integration and tool orchestration |
| MCP Server | Exposes structured commerce tools to the AI agent |
| Commerce API | Authentication, cart, menu, order processing and business validation |
| TiDB Cloud | Persistent commerce data |
| Neon PostgreSQL | Agent conversation checkpoints |

## 4. MCP Tools

The Agent accesses commerce functionality through nine MCP tools:

- `search_restaurants`
- `get_menu`
- `add_to_cart`
- `view_cart`
- `remove_from_cart`
- `preview_order`
- `place_order`
- `track_order`
- `preview_cancellation`
- `confirm_cancellation`

The Agent manages its MCP server as a request-scoped stdio subprocess. The separate `ordexa-mcp` Render service runs the same MCP implementation using Streamable HTTP at `/mcp`. Both transports call Commerce, which remains responsible for business logic and data changes. Remote MCP requests require a Commerce-compatible per-user bearer token; the token is forwarded to Commerce for user and ownership enforcement.

The remote MCP service's `/health/ready` endpoint checks the Commerce `/api/v1/ready` endpoint. Render's `ORDEXA_MCP_ALLOWED_HOSTS` must contain the exact hostname assigned to `ordexa-mcp`.

## 5. Key Workflows

**Conversational ordering:**
1. User sends a request through the frontend.
2. Agent API processes it using Gemini.
3. Agent invokes the appropriate MCP tool.
4. MCP communicates with the Commerce API.
5. Results return to the Agent and frontend.

**Checkout:**
1. User reviews the cart.
2. Commerce API generates an order preview.
3. User explicitly confirms the order.
4. Commerce API validates and processes the order.

## 6. Deployment

| Service | Platform |
|---|---|
| Frontend | Vercel |
| Agent API | Render |
| Commerce API | Render |
| Remote MCP | Render, Streamable HTTP |
| Commerce database | TiDB Cloud |
| Agent checkpoints | Neon PostgreSQL |

- Frontend: https://ordexa-gamma.vercel.app/
- Agent API: https://ordexa-agent.onrender.com
- Commerce API: https://ordexa-commerce.onrender.com
- Remote MCP endpoint: Render-assigned hostname, path `/mcp` (configured in `render.yaml`; verify after deployment)

## 7. Design Principles

- Separation of AI orchestration and commerce business logic.
- Structured MCP tool execution.
- User-scoped commerce operations.
- Server-side validation and explicit checkout approval.
- Independent persistence for commerce data and agent checkpoints.
- Independently deployable backend services.
