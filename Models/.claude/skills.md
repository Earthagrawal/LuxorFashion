# Models Directory

This directory defines the core data structures, schemas, and Pydantic/dataclass models used throughout the Agentic Commerce application.

## Key Components:
- **`models.py`**: General domain models used across different modules.
- **`mandate_models.py`**: Specific models related to payment mandates, subscriptions, or authorized transactions.

Agents need to reference this directory whenever they are constructing, validating, or parsing structured data moving between agents or databases.
