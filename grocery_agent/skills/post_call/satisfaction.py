"""Post-order customer satisfaction survey via handoff tool."""

from __future__ import annotations

from typing import Annotated

from line.events import AgentEndCall, AgentHandedOff, AgentSendText, UserTurnEnded
from line.llm_agent import handoff_tool


def build_satisfaction_survey(customer_name: str):
    """Return a handoff tool that runs a brief CSAT survey before hanging up."""

    @handoff_tool
    async def run_satisfaction_survey(
        ctx,
        customer_name_param: Annotated[str, "The customer's first name"] = customer_name,
        event=None,
    ):
        """Run a brief 1-5 satisfaction survey after the order is confirmed and the customer is ready to end the call."""
        name = customer_name_param or "there"

        if isinstance(event, AgentHandedOff):
            yield AgentSendText(
                text=(
                    f"Thank you for ordering with FreshMart, {name}! "
                    "Before you go, on a scale of 1 to 5, where 5 is excellent, "
                    "how satisfied were you with this call today?"
                ),
                interruptible=False,
            )
            return

        if isinstance(event, UserTurnEnded):
            user_response = event.content[0].content if event.content else ""
            yield AgentSendText(
                text=(
                    f"Thank you for your feedback — you said {user_response}. "
                    "We appreciate you shopping with FreshMart. Have a great day!"
                )
            )
            yield AgentEndCall()

    run_satisfaction_survey.__doc__ = (
        "Run a brief customer satisfaction survey (1-5 rating) after the order is fully confirmed "
        "and the customer has no more questions. Use before ending the call."
    )
    return run_satisfaction_survey
