# Ordexa --- Project Report

## 1. Abstract

Ordexa is a conversational food-ordering system built for the Twiggy
Genie challenge. It allows users to interact with food-commerce
functionality through natural language while using the Model Context
Protocol (MCP) as the tool interface between an AI Agent and the
Commerce API.

The system is designed to do more than generate food recommendations. It
connects conversational intent to validated commerce actions, including
restaurant discovery, menu retrieval, cart management, order preview,
explicit order approval, tracking, and cancellation.

A central design principle is that critical business rules must be
enforced by the Commerce layer. The AI Agent helps interpret user
intent, but it is not trusted as the sole enforcement mechanism for
dietary restrictions, allergen constraints, user ownership, or order
confirmation.

## 2. Problem statement

Traditional food-ordering interfaces require users to navigate multiple
screens and filters to discover restaurants, compare dishes, and
complete an order. A conversational interface can simplify this
interaction, but natural-language systems introduce risks: ambiguous
requests, incorrect assumptions, prompt injection, and attempts to
bypass business rules.

Ordexa addresses this by combining a conversational Agent with typed MCP
tools and an authoritative Commerce API.

## 3. Objectives

1.  Support natural-language restaurant and dish discovery.
2.  Connect the Agent to commerce operations through MCP.
3.  Maintain user-specific profile, cart, and order data.
4.  Enforce dietary, allergen, budget, and approval constraints in
    backend logic.
5.  Require order preview and explicit approval before placement.
6.  Provide order tracking and cancellation workflows.
7.  Evaluate the integrated system using the official 40-intent dataset.

## 4. Proposed solution

The user interacts with the Genie frontend. The Agent interprets the
request and calls the relevant MCP tool. The MCP integration forwards
the operation to the Commerce API, which validates the authenticated
user and the requested operation. The result is returned to the Agent
and presented in the conversation and supporting UI.

The Agent can ask clarification questions when required information is
missing. Before order placement, the system uses a preview/confirmation
workflow so the user can inspect the proposed order.

## 5. System architecture

``` text
Frontend
   |
   v
Agent API
   |
   v
Gemini-powered orchestration
   |
   v
MCP client and typed tools
   |
   v
Commerce API
   |
   +-- User/profile services
   +-- Restaurant/menu catalogue
   +-- Cart services
   +-- Order/confirmation services
   +-- Tracking/cancellation services
```

### Component responsibilities

-   **Frontend:** user interaction, conversation display, cart and order
    presentation.
-   **Agent API:** request handling and communication with the Agent.
-   **Agent/orchestrator:** intent interpretation, clarification, and
    tool selection.
-   **MCP layer:** typed tool interface between the Agent and Commerce.
-   **Commerce API:** authentication, authorization, persistence,
    validation, and business-rule enforcement.

## 6. Functional modules

### Restaurant discovery

Searches the available restaurant catalogue using supported criteria and
returns matching restaurants.

### Menu discovery

Retrieves menu items for a selected restaurant so the user can inspect
available dishes and prices.

### Cart management

Adds items and quantities to the authenticated user's cart and supports
cart inspection and updates.

### Order preview and approval

Validates the proposed order and generates a confirmation reference.
Placement requires the appropriate confirmation rather than relying on
an ambiguous conversational statement.

### Order lifecycle

Supports order placement, status tracking, and cancellation where the
order state permits it. The project includes an order lifecycle
simulator.

## 7. Safety and validation design

The system treats the Commerce API as the source of truth for critical
constraints.

-   User ownership is checked by the backend.
-   Dietary and allergen restrictions are validated in Commerce
    operations.
-   Unknown allergen metadata is not treated as proof that a dish is
    allergen-free.
-   Budget and confirmation requirements are checked by backend logic.
-   Preview and placement are separate operations.
-   Prompt injection or instructions in user text must not override
    backend policy.
-   Ambiguous cart changes should trigger clarification rather than an
    unsupported assumption.

## 8. Technology stack

The project uses the following technologies, as applicable to its
components:

-   Python and FastAPI for backend APIs.
-   Gemini for natural-language Agent reasoning.
-   MCP for typed tool integration.
-   LangGraph-based Agent orchestration.
-   React for the web frontend.
-   SQLite for the isolated evaluation database.

Confirm exact dependency versions and deployment configuration from the
repository before publishing a version-specific software inventory.

## 9. Verification and testing

Pre-evaluation verification reported 166 backend tests passed, 10
frontend unit tests passed, one browser end-to-end test passed, and a
production frontend build passed. The dedicated evaluation database
passed its integrity check and was initially empty.

These results establish pre-evaluation verification only. They do not
establish the official 40-intent score.

## 10. Official evaluation

The official integration evaluation uses 40 intent cases. Results must
be inserted after the run completes.

-   Total intents: 40
-   Passed: Pending
-   Failed: Pending
-   Unverified: Pending
-   Success rate: Pending
-   Constraint violations: Pending
-   Average tool calls: Pending
-   Latency: Pending
-   Cost: Not currently surfaced by the evaluation runner

## 11. Limitations and future work

-   Complete and review the official 40-intent evaluation.
-   Improve observability for model usage and cost if the provider
    exposes reliable usage data.
-   Expand test coverage for additional natural-language variations and
    ambiguous requests.
-   Continue validating the clarity of allergen and dietary
    communication.
-   Improve evaluation reporting and document reproducible setup
    instructions.

## 12. Conclusion

Ordexa demonstrates an architecture in which a conversational AI Agent
can access food-commerce capabilities through MCP while leaving critical
validation and state changes to the Commerce API. The
preview-and-approval workflow and backend enforcement are intended to
make conversational ordering more reliable than a prompt-only
implementation. The official evaluation remains necessary to quantify
end-to-end performance against the competition dataset.
