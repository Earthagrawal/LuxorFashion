# Merchant Agent Directory

This directory contains the implementation of the Merchant Agent, which manages the seller-side logic of the commerce platform.

## Key Components:
- **`agent.py`**: Defines the merchant agent's identity and high-level logic.
- **`server.py`**: Runs the API/communication server for the merchant agent.
- **`tools.py`**: Specific functions and tools available to the merchant agent (e.g., updating inventory, handling pricing, running promotions).
- **`catalog.py`**: Logic for managing the product catalog and inventory.
- **`agent.json`**: Configuration file for the agent.

Agents needing to understand how products are sourced, priced, or promoted should reference these files.
