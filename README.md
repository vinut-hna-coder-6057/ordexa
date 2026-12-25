# Ordexa

### From Conversation to Checkout, Seamlessly.

Ordexa is an AI-powered food commerce platform that enables users to discover restaurants, explore menus, manage carts, and place orders through conversational AI assistants.

Built around the **Model Context Protocol (MCP)**, Ordexa connects AI assistants with real-world food ordering services, transforming natural-language requests into actionable commerce workflows.

## ✨ Features

- **Conversational Food Discovery** – Discover restaurants and explore menus using natural language.
- **Restaurant Exploration** – Browse available restaurants, food items, and pricing.
- **Smart Cart Management** – Add, update, and remove items through conversational interactions.
- **Seamless Checkout** – Complete orders through a guided checkout workflow.
- **Order Tracking** – Check order status and follow order progress.
- **Order Cancellation** – Manage cancellations through supported commerce operations.
- **MCP Integration** – Connect AI assistants to food commerce capabilities through a remote MCP server.
- **Secure Operations** – Authentication, request validation, and confirmation-based order placement.

## 🏗️ Architecture

Ordexa connects conversational AI with food commerce operations through MCP.

```text
             User
               |
               v
        Genie Web Agent
               |
               v
       Remote MCP Server
       (Streamable HTTP)
               |
               v
      Twiggy Commerce API
               |
               v
       Commerce Operations
               |
       +-------+-------+
       |       |       |
  Restaurants Menus  Orders
                       |
                 +-----+------+
                 |            |
              Checkout     Tracking
```

## 🛠️ Technology Stack

- **AI:** Conversational AI, Agentic Workflows
- **Protocol:** Model Context Protocol (MCP)
- **Transport:** Streamable HTTP
- **Integration:** Commerce API
- **Security:** Authentication, Request Validation, Confirmation-based Actions

## 🔐 Safety & Reliability

- Authenticated access to commerce operations.
- Validation of user requests and order details.
- Explicit user confirmation before placing orders.
- Controlled execution of order-related actions.
- Reliable handling of commerce workflows.

## Commerce Restrictions and Order Approval

Commerce reads the signed-in user's dietary preference, allergen list and configured order budget from the stored profile. Vegetarian carts allow only `veg`; eggetarian carts allow `veg` and `egg`; non-vegetarian carts allow all three dataset values; Jain carts require `veg` and `jain_friendly=true`. Missing or malformed dish allergen metadata is rejected rather than treated as safe.

Order totals are recalculated from catalog prices and cart quantities. Orders above the profile budget remain available only after the user approves the exact preview and separately acknowledges its exact total. Orders above ₹2,000 require a separate acknowledgement even when they are within budget. Approvals and acknowledgements are stored against the authenticated user and one expiring preview; cart, price, restaurant or relevant profile changes make that approval unusable. Chat text and MCP tool calls cannot record approval. The authenticated checkout UI records approval, acknowledgements and final placement through Commerce endpoints.

## 🎯 Vision

Ordexa aims to make everyday commerce more accessible through conversational AI.

Instead of navigating multiple interfaces and manually completing every step, users can simply express what they need and interact with an AI assistant to discover, select, and order products.

**Turning conversations into real-world actions.**

---

*Ordexa — Intelligent Commerce, Connected.*

