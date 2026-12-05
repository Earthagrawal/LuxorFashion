# Shopping Agent Directory

This directory contains the core implementation of the Shopping Agent, which assists users in browsing, searching, and purchasing products.

## Key Components:
- **`agent.py`**: Defines the shopping agent's identity, behavior, and conversation flow.
- **`server.py`**: The server that exposes the shopping agent's capabilities to the frontend or other services.
- **`tools.py`**: The specific actions the shopping agent can take (e.g., search catalog, add to cart, query order status).
- **`a2a_client.py`**: Account-to-Account (A2A) client logic, used for specific checkout or transfer flows.
- **`agent.json`**: Configuration parameters for the shopping agent.

Agents modifying the user experience, chat flows, or purchase journey should start here.
