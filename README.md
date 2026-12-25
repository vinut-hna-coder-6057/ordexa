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

### Frontend

Start the frontend using the package scripts defined in the `frontend`
directory. The local development URL used during testing is
`http://127.0.0.1:5174`.

## Testing

Pre-evaluation verification reported:

-   Backend test suite: **166 passed**
-   Frontend unit tests: **10 passed**
-   Browser end-to-end test: **1 passed**
-   Production frontend build: **passed**
-   Evaluation database integrity check: **passed**
-   Evaluation database initially contained no evaluation users, carts,
    or orders.

These are pre-evaluation engineering checks. They are **not** the
official 40-intent competition evaluation score.

## Official evaluation

**Status: Pending.**

The official dataset contains 40 intent cases. The integration
evaluation must be run against the isolated evaluation database and the
local Agent and Commerce services. Add the resulting metrics here only
after the run completes and the report has been reviewed.

  Metric                  Result
  ----------------------- --------------------------------------
  Total intents           40
  Passed                  Pending
  Failed                  Pending
  Unverified              Pending
  Success rate            Pending
  Constraint violations   Pending
  Average tool calls      Pending
  Latency                 Pending
  Model/API cost          Not currently surfaced by the runner

## Security notes

-   Keep API keys, JWT secrets, database credentials, and `.env` files
    out of Git.
-   Use the dedicated evaluation database for official evaluation.
-   Do not use real customer payment information.
-   Do not claim that an order was placed unless Commerce confirms
    successful placement.

## Project status

The project has passed the documented pre-evaluation checks. The
official 40-intent integration evaluation and final results publication
remain outstanding.
