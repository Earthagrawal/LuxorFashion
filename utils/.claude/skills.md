# Utilities Directory

This directory contains cross-cutting utilities, helper functions, and shared logic used by multiple agents and modules in the system.

## Key Components:
- **`Auth`**: Helper functions and classes for managing OAuth, JWT, or other authentication mechanisms.
- **`Search`**: Shared logic for executing and formatting search queries (e.g., full-text or vector search).
- **`keys` / `mandates`**: Utility modules for managing cryptographic keys and payment mandates.
- **`logging_utils`**: Standardized logging setups to ensure consistent telemetry across all agents.
- **`helper`**: General-purpose helper functions for formatting, validation, and data manipulation.

Agents should utilize these shared tools rather than duplicating logic for common tasks like logging or authentication.
