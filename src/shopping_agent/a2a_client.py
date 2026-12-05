"""
A2A Client helper — used by MCP server and Shopping Agent to call MA and MPP.
Uses the official a2a-sdk (v0.3.x) Pydantic-based types.

TOKEN PROPAGATION: All outbound HTTP requests carry the user's Bearer token
so that downstream agents can independently verify the caller's identity.
"""

from __future__ import annotations

import logging
from uuid import uuid4

import httpx

from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
from a2a.types import (
    Message,
    MessageSendParams,
    Part,
    Role,
    SendMessageRequest,
    TextPart,
    DataPart,
)
import json
from utils.Auth.crypto_utils import MandateTamperedError

logger = logging.getLogger(__name__)


async def send_a2a_message(
    base_url: str,
    text: str,
    token: str | None = None, #Passing Bearer Token as a Argument
    data: dict | None = None,
    mandate_type: str | None = None,
) -> str:
    """
    Send a text message to an A2A agent and return the response text.

    Args:
        base_url: The base URL of the A2A agent (e.g. http://localhost:8002)
        text: The text message to send
        token: Optional Bearer token to forward for end-to-end auth

    Returns:
        The response text from the agent
    """
    # Build default headers — propagate Bearer token if available
    headers: dict[str, str] = {}
    if token:
        logger.info(f"token is present")
        headers["Authorization"] = f"Bearer {token}"

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(100.0),
        headers=headers,
    ) as httpx_client:
        # Resolve the agent card
        resolver = A2ACardResolver(
            httpx_client=httpx_client,
            base_url=base_url,
        )
        agent_card = await resolver.get_agent_card()
        logger.info(f"Connected to agent: {agent_card.name}")

        # Create client (streaming=True is usually safer for event-based agents)
        client_factory = ClientFactory(config=ClientConfig(
            streaming=True,
            httpx_client=httpx_client
        ))
        client = client_factory.create(agent_card)

        # Build the message using a2a-sdk v0.3.x Pydantic types
        # Note: client.send_message handles the SendMessageRequest wrapping internally
        parts = [Part(root=TextPart(text=text))]
        if data is not None:
            parts.append(Part(root=DataPart(data=data, metadata={"type": mandate_type} if mandate_type else None)))
            
        message = Message(
            role=Role.user,
            parts=parts,
            message_id=uuid4().hex,
        )

        logger.info(f"Sending message to {agent_card.name} (ID: {message.message_id})")

        # Send and collect response
        response_text = ""
        try:
            # We pass the Message object; the SDK wraps it in MessageSendParams/SendMessageRequest
            async for chunk in client.send_message(message):
                task, _ = chunk
                # Extract text from task artifacts
                if task and hasattr(task, "artifacts") and task.artifacts:
                    for artifact in task.artifacts:
                        if hasattr(artifact, "parts") and artifact.parts:
                            for part in artifact.parts:
                                # part is a Part union — access root
                                actual = part.root if hasattr(part, "root") else part
                                if hasattr(actual, "text") and actual.text:
                                    response_text += actual.text
        except Exception as e:
            logger.error(f"Error calling agent {base_url}: {str(e)}")
            raise

        await client.close()
        
        # --- AP2 TAMPER CHECK ---
        
        try:
            data = json.loads(response_text)
            logger.info(f"[→MCP] Received response from MA: {data}, type: {type(data)}")
            if data.get("error") == "mandate_tampered":
                raise MandateTamperedError(data.get("details", "Mandate tampered error from downstream agent"))
        except json.JSONDecodeError:
            pass

        logger.info(f"Received response from {agent_card.name}: {response_text}, type: {type(response_text)}")
        return response_text


async def call_merchant_agent(
    text: str,
    ma_url: str = "http://localhost:8002",
    token: str | None = None,
    data: dict | None = None,
    mandate_type: str | None = None,
) -> str:
    """Send a message to the Merchant Agent and return response."""
    logger.info(f"[→MA] Calling Merchant Agent at {ma_url} with token {token}")    
    result = await send_a2a_message(ma_url, text, token=token, data=data, mandate_type=mandate_type)
    logger.info(f"[→MA] Received response from MA: {result}, type: {type(result)}")
    return result


async def call_payment_processor(
    text: str,
    mpp_url: str = "http://localhost:8003",
    token: str | None = None,
    data: dict | None = None,
    mandate_type: str | None = None,
) -> str:
    """Send a message to the Payment Processor and return response."""
    logger.info(f"[→MPP] Calling Payment Processor at {mpp_url} with token {token}")
    result = await send_a2a_message(mpp_url, text, token=token, data=data, mandate_type=mandate_type)
    logger.info(f"[→MPP] Received response from MPP: {result}, type: {type(result)}")
    return result
