"""Cartesia Line tools for CRM customer lookup."""

from __future__ import annotations

from typing import Annotated

from line.llm_agent import loopback_tool

from grocery_agent.core.kb_client import query_kb
from grocery_agent.skills.crm.store import CRMStore
from grocery_agent.skills.ordering.basket import CallSession

_IDENTITY_REQUIRED = (
    "Customer identity has not been verified yet. Ask for their full name and phone number "
    "on file, then call verify_customer_identity before proceeding."
)


def build_crm_tools(session: CallSession, crm: CRMStore) -> list:
    """Create per-call CRM tools bound to the session state."""

    @loopback_tool
    async def verify_customer_identity(
        ctx,
        full_name: Annotated[str, "Customer's full name as they stated it"],
        phone_number: Annotated[
            str, "Phone number on the account as the customer stated it (any common format)"
        ],
    ):
        """Verify the caller's identity against CRM using name and phone before taking orders."""
        if session.identity_verified and session.customer is not None:
            return f"Identity already verified for {session.customer.name}."

        customer = crm.verify(full_name, phone_number)
        if customer is None:
            return (
                "No matching customer record found for that name and phone number. "
                "Ask the caller to double-check their information, or offer transfer_call "
                "to a human agent."
            )

        session.customer = customer
        session.identity_verified = True
        first = customer.name.split()[0]
        return (
            f"Identity verified: {customer.name} (phone {customer.phone}). "
            f"You may now help with their order. Address them as {first}."
        )

    @loopback_tool
    async def get_customer_profile(ctx):
        """Look up the calling customer's name, address, and default payment method."""
        if not session.identity_verified or session.customer is None:
            return _IDENTITY_REQUIRED
        c = session.customer
        return (
            f"Customer: {c.name}\n"
            f"Phone: {c.phone}\n"
            f"Delivery address: {c.address}\n"
            f"Default payment method: {c.payment_method}"
        )

    @loopback_tool
    async def lookup_customer_from_knowledge_base(ctx):
        """Look up the calling customer's record from the CRM knowledge base."""
        if not session.identity_verified or session.customer is None:
            return _IDENTITY_REQUIRED
        phone = session.customer.phone
        content = await query_kb(
            ctx,
            f"customer phone {phone} name address payment method",
            filters={"source": "crm", "phone": phone},
            top_k=3,
        )
        if content:
            return content

        c = session.customer
        return (
            f"Customer: {c.name}\n"
            f"Phone: {c.phone}\n"
            f"Delivery address: {c.address}\n"
            f"Default payment method: {c.payment_method}\n"
            f"(Source: local CRM CSV fallback)"
        )

    return [verify_customer_identity, get_customer_profile, lookup_customer_from_knowledge_base]
