# API Exploration

## 1. API Overview

Ordexa interacts with the existing Twiggy Commerce system through two interfaces:

**Commerce REST API**

- Base URL: `https://d8xv89u1rkjzw.cloudfront.net/api`
- Responsible for authentication and commerce-related backend operations.
- Uses HTTP requests and JSON responses.

**Remote MCP Server**

- Endpoint: `https://d8xv89u1rkjzw.cloudfront.net/mcp`
- Transport: Streamable HTTP.
- Authentication: Bearer token.
- Exposes commerce functionality as tools that AI assistants can discover and invoke.

## 2. Authentication

Authentication is required to identify users and associate commerce operations with their accounts.

The public technical reference identifies these authentication operations:

- `POST /api/auth/login` – User login.
- `POST /api/eval/token` – Generates a token for evaluation/testing purposes.

The MCP client sends the authenticated user's token through the HTTP Authorization header.

```http
Authorization: Bearer <token>
```

The MCP server uses the authenticated session to identify the user when executing commerce operations.

## 3. User Profile

User profiles contain information that helps personalize restaurant discovery and ordering.

The documented test profiles demonstrate these fields:

| Field | Purpose |
|---|---|
| Diet | Dietary preference, such as vegetarian or Jain |
| Allergens | Ingredients the user must avoid |
| Budget | User's spending preference |
| City | Location used for restaurant discovery |

These preferences are important for filtering restaurants and preventing unsuitable food recommendations.

## 4. Restaurant Discovery

### search_restaurants

Searches for restaurants based on the user's request and preferences.

Expected functionality:
- Search restaurants.
- Consider user location.
- Apply dietary restrictions.
- Consider budget constraints.
- Avoid restaurants or dishes that violate applicable restrictions.

### get_menu

Retrieves menu information for a selected restaurant.

Expected functionality:
- Retrieve food items.
- Display item names and prices.
- Identify dietary information.
- Check ingredient and allergen compatibility.

## 5. Cart Management

### add_to_cart

Adds selected food items to the user's cart.

Expected functionality:
- Identify the selected restaurant and food item.
- Validate item availability.
- Check dietary restrictions and allergens.
- Add the requested quantity.

### view_cart

Retrieves the current cart contents.

Expected functionality:
- Display selected food items.
- Show quantities.
- Retrieve current pricing.
- Review the cart before checkout.

## 6. Order Management

### preview_order

Generates an order preview before actual placement.

The documented implementation returns a confirmation ID that is valid for five minutes.

Expected functionality:
- Review cart contents.
- Verify order details.
- Display the order total.
- Obtain user confirmation.

### place_order

Places the order after confirmation.

Important requirements:
- Requires a valid confirmation ID.
- Confirmation must correspond to the exact cart.
- Confirmation cannot be reused.
- Orders above ₹2,000 require additional acknowledgement.

### track_order

Retrieves the status of an existing order.

Expected functionality:
- Identify the order.
- Retrieve current order status.
- Communicate progress to the user.

### cancel_order

Handles cancellation of an eligible order.

Expected functionality:
- Identify the order.
- Check cancellation eligibility.
- Execute cancellation when permitted.
- Return the cancellation result.

## 7. Difference Between REST API and MCP

| REST API | MCP |
|---|---|
| Provides application endpoints | Provides standardized AI-tool interaction |
| Uses HTTP methods such as GET and POST | Uses MCP operations over a supported transport |
| Application defines endpoint behaviour | MCP server exposes tools and their input schemas |
| Directly handles business operations | Allows AI clients to discover and invoke capabilities |

### Example

When a user asks:

"Find a vegetarian pizza restaurant."

1. The LLM understands the request.
2. The agent identifies the required restaurant-search capability.
3. The MCP client invokes `search_restaurants`.
4. The MCP server executes the corresponding commerce operation.
5. The Commerce API provides restaurant information.
6. The MCP server returns the result.
7. The agent presents the information to the user.

## 8. Error Handling

The documented MCP implementation returns structured results.

Important error-handling considerations:

- Invalid authentication.
- Missing required arguments.
- Invalid restaurant or item identifiers.
- Unavailable food items.
- Dietary restriction violations.
- Expired order confirmations.
- Invalid order cancellation requests.
- Commerce API failures.

MCP tool errors can include an `isError` indicator and an error code.

## 9. Important Observations

1. User authentication is important for associating operations with individual users.
2. Dietary preferences and allergens must influence food recommendations.
3. MCP provides a standardized interface between AI assistants and commerce functionality.
4. Cart operations should be validated before checkout.
5. Order preview and order placement must remain separate operations.
6. Order confirmation should be validated before executing a purchase.
7. The Commerce API should remain the source of truth for actual prices and order status.

## 10. Items Requiring Further Verification

- Exact request and response schemas for all eight tools.
- Complete REST API endpoint catalogue.
- Login request and response structure.
- Profile retrieval and update operations.
- Restaurant search filters and sorting.
- Menu item identifiers and dietary metadata.
- Cart persistence and ownership rules.
- Order lifecycle and cancellation restrictions.
- Exact authentication and token expiration behaviour.

