# ---------------------------------------------------------------------------
# Agent Executor — bridges A2A ↔ LangGraph Shopping Agent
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
logger = setup_logging("shopping_agent")

class ShoppingAgentExecutor(AgentExecutor):
    """Wraps the LangGraph SA for the A2A protocol."""

    def __init__(self) -> None:
        from src.shopping_agent.agent import shopping_agent
        self.agent = shopping_agent

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        logger.info(f"[SA] Executing task for context: {context.context_id}")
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
                        "Shopping Agent is thinking..."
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

        logger.info(f"[SA] Received user query: {user_text[:100]}...")

        try:
            logger.info("[SA] Invoking LangGraph agent...")
            result = await self.agent.ainvoke(
                {"messages": [HumanMessage(content=user_text)]}
            )

            ai_messages = [
                m for m in result["messages"]
                if hasattr(m, "type") and m.type == "ai" and m.content
            ]
            response_text = (
                ai_messages[-1].content if ai_messages else "No response generated."
            )

            await event_queue.enqueue_event(
                TaskArtifactUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    artifact=new_text_artifact(
                        name="shopping_response",
                        text=response_text,
                    ),
                )
            )
            # Mark completed
            logger.info("[SA] Task completed successfully.")
            await event_queue.enqueue_event(
                TaskStatusUpdateEvent(
                    task_id=context.task_id,
                    context_id=context.context_id,
                    final=True,
                    status=TaskStatus(state=TaskState.completed),
                )
            )

        except Exception as e:
            logger.error(f"[SA] Error during execution: {str(e)}")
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
        raise Exception("Cancel not supported for Shopping Agent")