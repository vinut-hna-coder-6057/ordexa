# Ordexa --- Architecture and Request Flow

## 1. High-level architecture

``` mermaid
flowchart TD
    U[User] --> FE[Genie Web Frontend]
    FE --> API[Agent API - FastAPI]
    API --> AG[Gemini-powered Agent]
    AG --> OR[Agent Orchestration]
    OR --> MC[MCP Client]
    MC --> MT[Typed MCP Tools]
    MT --> CO[Twiggy Commerce API]
    CO --> US[User and Profile Services]
    CO --> RS[Restaurant and Menu Catalogue]
    CO --> CA[Cart Services]
    CO --> OD[Order and Confirmation Services]
    CO --> TR[Tracking and Cancellation]
    CO --> DB[(Database)]
    CO --> MT
    MT --> MC
    MC --> AG
    AG --> API
    API --> FE
```

## 2. Component boundaries

### Frontend

The frontend owns presentation and user interaction. It displays the
conversation, tool activity, cart information, and order-related
information. It should not be treated as the authority for business
constraints.

### Agent API

The Agent API receives frontend requests and coordinates the
conversational workflow. It provides the boundary between the browser
and the Agent runtime.

### Agent and orchestration

The Agent interprets natural-language intent, determines which
information is missing, asks clarification questions, and selects tools.
It should report tool outcomes faithfully and must not claim a commerce
action succeeded when the tool reports failure.

### MCP client and tools

The MCP integration exposes commerce operations through typed tool
contracts. Tool calls are the controlled interface used by the Agent to
request commerce actions.

### Commerce API

Commerce is authoritative for authentication, authorization,
persistence, and business rules. It validates operations independently
of the Agent's instructions.

## 3. MCP tool contract

  -----------------------------------------------------------------------
  Tool                    Input intent            Expected responsibility
  ----------------------- ----------------------- -----------------------
  `search_restaurants`    Search criteria         Return matching
                                                  restaurants

  `get_menu`              Restaurant identifier   Return menu information

  `add_to_cart`           Item and quantity       Validate and add to the
                                                  user's cart

  `view_cart`             Authenticated user      Return the user's cart
                          context                 

  `preview_order`         Proposed order details  Validate and create a
                                                  confirmation reference

  `place_order`           Valid confirmation      Place the approved
                          reference               order

  `track_order`           Order reference         Return the order's
                                                  current status

  `cancel_order`          Order reference         Cancel when allowed by
                                                  the order state
  -----------------------------------------------------------------------

The authenticated user context must be applied consistently so one user
cannot access another user's cart or order.

## 4. Order approval sequence

``` mermaid
sequenceDiagram
    participant User
    participant Agent
    participant MCP
    participant Commerce

    User->>Agent: Request an order
    Agent->>MCP: Search/menu/cart tools
    MCP->>Commerce: Validated commerce requests
    Commerce-->>MCP: Tool results
    MCP-->>Agent: Results
    Agent-->>User: Show cart and ask for approval
    User->>Agent: Approve preview
    Agent->>MCP: preview_order
    MCP->>Commerce: Validate proposed order
    Commerce-->>MCP: Preview and confirmation reference
    MCP-->>Agent: Preview result
    Agent-->>User: Present order preview
    User->>Agent: Explicitly confirm placement
    Agent->>MCP: place_order with confirmation
    MCP->>Commerce: Validate confirmation and place
    Commerce-->>MCP: Authoritative placement result
    MCP-->>Agent: Placement result
    Agent-->>User: Report confirmed outcome
```

The implementation should preserve the distinction between previewing an
order and placing it. A preview is not a placed order.

## 5. Constraint enforcement

The Agent may help explain restrictions and ask clarifying questions,
but Commerce must enforce critical constraints at the point of
operation. This reduces the risk that prompt injection, model mistakes,
or misleading conversational context can bypass policy.

Examples include:

-   Authenticated user ownership.
-   Dietary and allergen validation.
-   Budget checks and required acknowledgements.
-   Confirmation validity and expiry.
-   Order-state rules for tracking and cancellation.

## 6. Evaluation isolation

The official integration evaluation uses dedicated local services and a
dedicated SQLite database/checkpoint store. The evaluation environment
uses separate ports from normal development services.

  -----------------------------------------------------------------------------------------------
  Service                             Evaluation address
  ----------------------------------- -----------------------------------------------------------
  Commerce API                        `http://127.0.0.1:8102`

  Agent API                           `http://127.0.0.1:8103`

  Evaluation database                 `backend/data/evaluation/ordexa_eval.sqlite3`

  Evaluation checkpoints              `backend/data/evaluation/ordexa_eval_checkpoints.sqlite3`
  -----------------------------------------------------------------------------------------------

Do not point evaluation runs at the normal development database. Keep
secrets outside documentation and source control.
