# AI Usage Documentation

## 1. Overview

Ordexa uses generative AI to provide a conversational food-ordering experience. The AI assistant understands user requests, identifies relevant actions and interacts with commerce functionality through MCP tools.

## 2. AI Technologies

| Technology | Purpose |
|---|---|
| Gemini | Natural-language understanding and assistant response generation |
| Model Context Protocol (MCP) | Structured tool integration between the Agent and Commerce API |
| FastAPI | Agent service and tool orchestration |

## 3. AI Capabilities

The AI assistant supports:

- Understanding natural-language food and restaurant requests.
- Restaurant discovery and menu exploration.
- Selecting appropriate commerce tools based on user intent.
- Cart management and order-preview interactions.
- Assisting with order tracking and eligible cancellations.
- Communicating tool results in conversational responses.

## 4. Tool Usage

The Agent uses ten MCP tools:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `remove_from_cart`
6. `preview_order`
7. `place_order`
8. `track_order`
9. `preview_cancellation`
10. `confirm_cancellation`

The AI selects tools based on the user's request. The Commerce API performs business validation and handles authoritative data operations.

`search_restaurants` forwards city, cuisine, rating, open-state, price-band,
limit, and offset filters to Commerce in one request. Commerce applies the
filters and pagination in its database query and returns the current page with
total-result metadata. The MCP tool does not fetch all pages automatically;
additional results require a subsequent request with a new offset.

## 5. Human Approval and Validation

AI-generated responses do not independently authorize purchases.

- Users can review order details before checkout.
- Order placement requires explicit user confirmation.
- Cancellation requires `preview_cancellation`, a clear new user approval,
  and `confirm_cancellation` using the exact preview token.
- The Commerce API validates commerce operations.
- Business rules and persistent state changes remain backend-controlled.

## 6. Data Handling

- Agent conversation checkpoints are maintained separately from commerce data.
- Commerce operations use authenticated, user-scoped API workflows.
- AI orchestration is separated from direct database operations.
- API credentials and environment secrets are maintained through deployment environment variables rather than committed source files.

## 7. Summary

AI in Ordexa acts as a conversational interface and orchestration layer. Gemini interprets user requests, MCP provides structured access to commerce operations, and the Commerce API ensures that business rules and order processing remain under backend control.
