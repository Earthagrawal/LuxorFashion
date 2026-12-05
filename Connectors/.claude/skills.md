# Connectors Module

This directory contains client implementations for connecting to external systems and databases. 

## Key Components:
- **`eventhub_client.py`**: Manages connections and event streaming with Azure EventHub.
- **`llm_client.py`**: Handles interactions with Large Language Models (LLMs) used by the agents.
- **`neo4j_client.py`**: Interface for interacting with the Neo4j graph database, likely used for the knowledge graph or complex relationship queries.

Agents can reference this directory when they need to push events, query graph data, or interface with AI models.
