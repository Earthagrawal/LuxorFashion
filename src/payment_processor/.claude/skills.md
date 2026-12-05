# Payment Processor Directory

This directory contains the implementation of the Payment Processor Agent, responsible for securely handling financial transactions and mandates.

## Key Components:
- **`agent.py`**: Defines the payment processor agent's identity and flow.
- **`server.py`**: Handles incoming payment requests, webhooks, and secure communications.
- **`tools.py`**: Specific functions for processing payments, managing mandates, and interacting with payment gateways (like Razorpay).
- **`agent.json`**: Configuration for the payment processor agent.

Agents dealing with checkout flows, refunds, subscriptions, or payment states must reference this directory.
