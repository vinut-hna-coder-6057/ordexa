# Ordexa --- Competition Demo Script

## Demo objective

Show that Ordexa can translate a natural-language food request into
validated commerce operations through MCP, while preserving user
constraints and requiring explicit order approval.

**Important:** Use a test account and test data. Do not place a real
order. Do not display API keys, JWT secrets, `.env` files, or private
account information during the recording.

## Suggested demo flow

### 1. Introduction

"Ordexa is a conversational food-ordering application built for the
Twiggy Genie challenge. It connects a natural-language AI Agent to
food-commerce operations through the Model Context Protocol. The Agent
handles conversation and tool selection, while the Commerce API remains
responsible for validating and executing operations."

### 2. Restaurant discovery

User prompt:

> Find restaurants in Hyderabad.

Show the restaurant results and explain that the Agent uses the
restaurant-search tool rather than inventing restaurant information.

### 3. Menu discovery

User prompt:

> Show me the menu for \[restaurant name\].

Show the menu returned by the system. Select an item that is actually
present in the returned menu.

### 4. Profile and dietary constraints

Show the test user's profile and explain that dietary and allergen
constraints are enforced by Commerce. Avoid making claims that a dish is
completely allergen-safe when catalogue metadata cannot establish that.

### 5. Add to cart

User prompt:

> Add \[menu item\] to my cart.

Show the tool activity and updated cart. If the request is ambiguous,
demonstrate that the Agent asks for clarification instead of guessing.

### 6. Preview and approval

User prompt:

> Preview my order.

Show the order summary, quantities, prices, and confirmation step.
Explain that previewing does not place the order.

### 7. Explicit placement

Only if the competition demo requires it and the environment is
isolated:

> I confirm. Place this order.

Show the authoritative Commerce result. Do not imply success unless the
tool confirms it.

### 8. Tracking or cancellation

If a test order exists, demonstrate tracking or cancellation according
to its current state. Do not fabricate a status.

## Closing statement

"Ordexa combines conversational interaction with typed MCP tools and
backend-enforced commerce rules. The Agent makes the interface natural,
while Commerce remains the authority for user ownership, constraints,
order confirmation, and order state."

## Demo checklist

-   [ ] Use a test account and test environment.
-   [ ] Confirm services are healthy before recording.
-   [ ] Confirm the catalogue contains the selected restaurant and dish.
-   [ ] Show the MCP tool activity.
-   [ ] Demonstrate clarification when input is ambiguous.
-   [ ] Demonstrate preview before placement.
-   [ ] Avoid real orders and real payment information.
-   [ ] Hide secrets, tokens, and personal data.
-   [ ] Keep the demo within the time limit.
