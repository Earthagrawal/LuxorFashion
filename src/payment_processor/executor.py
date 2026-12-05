# ---------------------------------------------------------------------------
# Agent Executor — bridges A2A ↔ LangGraph Payment Processor
# ---------------------------------------------------------------------------
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.types import (
    TaskArtifactUpdateEvent,
    TaskState,
    TaskStatus,
    TaskStatusUpdateEvent,
)
from a2a.utils.artifact import new_text_artifact
from a2a.utils.message import new_agent_text_message
from a2a.utils.task import new_task
from langchain_core.messages import HumanMessage

from utils.logging_utils.logger import setup_logging
logger = setup_logging("payment_processor")

class PaymentProcessorExecutor(AgentExecutor):
    """Wraps the LangGraph MPP for the A2A protocol."""

    def __init__(self) -> None:
        from src.payment_processor.agent import payment_processor_agent
        self.agent = payment_processor_agent

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        logger.info(f"[MPP] Processing payment request for context: {context.context_id}")
        task = context.current_task or new_task(context.message)
        await event_queue.enqueue_event(task)

        # Signal "working"
        await event_queue.enqueue_event(
            TaskStatusUpdateEvent(
                task_id=context.task_id,
                context_id=context.context_id,
                final=False,
                status=TaskStatus(
                    state=TaskState.working,
                    message=new_agent_text_message(
                        "Payment Processor is handling your transaction..."
                    ),
                ),
            )
        )

        # Extract user text from A2A message
        user_text = ""
        if context.message and context.message.parts:
            for part in context.message.parts:
                actual = part.root if hasattr(part, 'root') else part
                if hasattr(actual, 'text') and actual.text:
                    user_text += actual.text
                if hasattr(actual, 'data') and actual.data:
                    import json
                    mandate_type = actual.metadata.get('type', 'Payload') if actual.metadata else 'Payload'
                    user_text += f"\n\nHere is the {mandate_type}:\n{json.dumps(actual.data)}"

        logger.info(f"[MPP] Received payment mandate data: {user_text[:100]}...")

        # --- AP2 MANDATE VERIFICATION ---
        import json
        from Models.mandate_models import PaymentMandate
        from utils.Auth.crypto_utils import verify_mandate, load_public_key, MandateTamperedError

        try:
            blocks = []
            depth = 0
            start = -1
            for i, char in enumerate(user_text):
                if char == '{':
                    if depth == 0:
                        start = i
                    depth += 1
                elif char == '}':
                    depth -= 1
                    if depth == 0 and start != -1:
                        blocks.append(user_text[start:i+1])
                        
            for block in blocks:
                try:
                    data = json.loads(block)
                    if "billing_mode" in data and "amount" in data and "sku_id" in data:
                        logger.info("[MPP] Found PaymentMandate in request, verifying signature...")
                        mandate = PaymentMandate.model_validate(data)
                        if mandate.user_authorization:
                            pub_key = load_public_key("user", mandate.user_id)
                            verify_mandate(mandate, mandate.user_authorization, pub_key)
                            logger.info(f"[AP2-CRYPTO] Verified PaymentMandate {mandate.mandate_id} Signature")
                        else:
                            raise MandateTamperedError("Missing user_authorization signature")
                except json.JSONDecodeError:
                    pass
        except MandateTamperedError as e:
            logger.error(f"[AP2-CRYPTO] TAMPER DETECTED on PaymentMandate! {e}")
            await event_queue.enqueue_event(
                TaskStatusUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    final=True,
                    status=TaskStatus(
                        state=TaskState.failed,
                        message=new_agent_text_message(json.dumps({"error": "mandate_tampered", "details": str(e)})),
                    ),
                )
            )
            return

        try:
            logger.info("[MPP] Invoking payment processing agent...")
            result = await self.agent.ainvoke(
                {"messages": [HumanMessage(content=user_text)]}
            )

            # Get the last message content (which is a ToolMessage if return_direct=True, or AIMessage)
            last_msg = result["messages"][-1] if result["messages"] else None
            response_text = last_msg.content if last_msg and hasattr(last_msg, "content") else "No response generated."

            await event_queue.enqueue_event(
                TaskArtifactUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    artifact=new_text_artifact(
                        name="payment_result",
                        text=response_text,
                    ),
                )
            )

            # Mark completed
            logger.info("[MPP] Payment task completed.")
            await event_queue.enqueue_event(
                TaskStatusUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    final=True,
                    status=TaskStatus(state=TaskState.completed),
                )
            )

        except Exception as e:
            logger.error(f"[MPP] Error during payment: {str(e)}")
            await event_queue.enqueue_event(
                TaskStatusUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    final=True,
                    status=TaskStatus(
                        state=TaskState.failed,
                        message=new_agent_text_message(f"Error: {str(e)}"),
                    ),
                )
            )

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        raise Exception("Cancel not supported for Payment Processor")