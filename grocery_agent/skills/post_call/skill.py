"""Post-call skill: satisfaction survey and graceful hangup."""

from __future__ import annotations

from grocery_agent.skills.ordering.basket import CallSession
from grocery_agent.skills.post_call.satisfaction import build_satisfaction_survey


class PostCallSkill:
    name = "post_call"

    def prompt_section(self, session: CallSession) -> str:
        return """## Post-call
Tools: run_satisfaction_survey, end_call.

After the order is confirmed and the customer has no more questions:
1. Thank the customer.
2. Offer the satisfaction survey via run_satisfaction_survey.
3. End the call with end_call after the survey or if the customer declines."""

    def build_tools(self, session: CallSession) -> list:
        name = session.customer.name if session.customer else "there"
        return [build_satisfaction_survey(name)]
