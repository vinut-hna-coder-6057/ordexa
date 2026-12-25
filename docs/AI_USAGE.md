# AI usage record

Ordexa uses a language model through the Agent API to interpret natural-language food requests and produce conversational responses. LangGraph coordinates the interaction and calls the MCP tools for supported restaurant, menu, cart, preview, placement, tracking, and cancellation operations.

The model is not the authority for a user's identity, permissions, dish price, cart total, dietary/allergen enforcement, order approval, order state, or delivery ETA. Commerce validates those operations and supplies the data used by the Agent. The frontend does not send credentials to the model.

AI assistance was also used during development to inspect code, propose focused changes, and draft regression tests and documentation. Changes were reviewed against the existing service boundaries and tests. This record does not claim that every generated conversational response or all 40 official evaluation intents have been verified. A live official-intent evaluation was not run as part of this work.
