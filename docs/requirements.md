# Ordexa — Project Requirements

## 1. Project Overview

Ordexa is an AI-powered conversational food ordering platform that enables users to discover restaurants, explore menus, manage carts and place orders through a conversational assistant.

## 2. Functional Requirements

### User Management
- Users can register and log in.
- Users can manage their profiles and preferences.
- Protected operations must be associated with authenticated users.

### Restaurant Discovery
- Users can search for restaurants.
- Users can filter restaurants using supported criteria.
- Users can explore restaurant details and menus.

### Menu and Cart Management
- Users can browse available dishes.
- Users can filter dishes using dietary and allergen preferences.
- Users can add, update, remove and view cart items.

### AI Assistant
- Users can interact with the assistant using natural language.
- The assistant can interpret restaurant and food-related requests.
- The assistant can invoke MCP tools to perform supported commerce operations.
- Users can receive conversational responses and streamed updates.

### Order Management
- Users can preview orders before checkout.
- Users must explicitly approve order placement.
- The backend must validate orders before processing.
- Users can view order details, track status and request eligible cancellations.

## 3. Non-Functional Requirements

| Requirement | Description |
|---|---|
| Security | Authenticated access and user-scoped operations |
| Reliability | Independent backend services and readiness checks |
| Data integrity | Server-side validation of commerce operations |
| Maintainability | Modular frontend, Agent and Commerce services |
| Scalability | Independently deployable application services |
| Usability | Conversational and straightforward ordering experience |
| Persistence | Durable storage for commerce data and agent checkpoints |

## 4. Technical Requirements

- React and Vite for the frontend.
- Python and FastAPI for backend services.
- Gemini for AI-powered interactions.
- Model Context Protocol for structured tool execution.
- TiDB Cloud for commerce persistence.
- Neon PostgreSQL for Agent checkpoint storage.
- Vercel and Render for application deployment.

## 5. Business Rules

- Users must authenticate before accessing protected operations.
- Cart and order operations must remain user-specific.
- Dietary and allergen restrictions must be handled during relevant commerce operations.
- Order previews must be generated before checkout.
- Order placement requires explicit user approval.
- The Commerce API remains responsible for authoritative business validation.

## 6. System Constraints

- AI-generated responses must not independently modify persistent commerce data.
- Commerce operations must go through validated backend workflows.
- Agent conversation persistence must remain separate from commerce persistence.
- External AI and database services require valid deployment configuration.

## 7. Expected Outcome

A deployed full-stack conversational food ordering application integrating AI, MCP-based tool orchestration and validated commerce operations.
