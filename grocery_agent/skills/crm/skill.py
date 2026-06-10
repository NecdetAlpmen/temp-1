"""CRM skill: caller recognition and profile tools."""

from __future__ import annotations

from grocery_agent.skills.crm.store import CRMStore
from grocery_agent.skills.crm.tools import build_crm_tools
from grocery_agent.skills.ordering.basket import CallSession


class CrmSkill:
    name = "crm"

    def __init__(self, crm: CRMStore):
        self._crm = crm

    def prompt_section(self, session: CallSession) -> str:
        if session.identity_verified and session.customer is not None:
            customer = session.customer
            return f"""## Customer (CRM)
Identity verified: {customer.name} ({customer.phone}).

Tools: get_customer_profile, lookup_customer_from_knowledge_base.
Use get_customer_profile for address and payment on file — one tool call is enough."""

        return """## Customer verification (required first)
The caller is NOT verified yet. Before any ordering (basket changes, delivery, checkout):
1. Ask for their full name and the phone number on their FreshMart account.
2. Call verify_customer_identity with exactly what they said.
3. If verification fails, ask them to repeat or offer transfer_call — do not take orders.
4. Only after verify_customer_identity succeeds may you use ordering tools or share account details.

Tools: verify_customer_identity, get_customer_profile, lookup_customer_from_knowledge_base."""

    def build_tools(self, session: CallSession) -> list:
        return build_crm_tools(session, self._crm)
