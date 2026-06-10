"""Ordering skill: catalog search, basket management, and checkout."""

from __future__ import annotations

from grocery_agent.skills.ordering.basket import CallSession
from grocery_agent.skills.ordering.tools import build_ordering_tools


class OrderingSkill:
    name = "ordering"

    def prompt_section(self, session: CallSession) -> str:
        verified = session.identity_verified and session.customer is not None
        identity_note = ""
        if not verified:
            identity_note = (
                "Do NOT add items or checkout until verify_customer_identity succeeds.\n"
            )

        return f"""## Ordering
Tools: search_products_from_knowledge_base, search_grocery_items, list_grocery_categories,
knowledge_base (policies), add_to_basket, remove_from_basket, get_basket_status,
get_delivery_options, confirm_order.

{identity_note}Flow:
1. Help the caller find and add items. Confirm ambiguous items before adding.
2. When asked, call get_basket_status and read back quantities and prices exactly as returned.
3. Checkout: once delivery window and payment method are known, read the FULL basket, total,
   address, delivery window, and payment method, then ask "Shall I place the order?"
   Do not ask if they want to add more items during checkout unless they bring it up.
4. Only call confirm_order when the customer explicitly confirms after that readback (e.g. "yes, place the order").
   "Go ahead" before a readback does not count as confirmation.

Rules:
- Keep responses short — one or two sentences unless reading back a basket or order summary.
- Speak prices as dollars and cents (e.g. "four dollars and forty-nine cents").
- Quote prices only from tool results — never estimate.
- Recognized customers may use cash on delivery when they ask — pass that as payment_method to confirm_order.
- If the customer says yes/confirm/place the order after a summary, call confirm_order immediately with their exact words.
- After answering a policy question, reply briefly — do not repeat the opening greeting.
- If an item is out of stock, use search_grocery_items with in_stock_only=true to suggest same-category alternatives.
- Never invent items, prices, or stock — always use tools."""

    def build_tools(self, session: CallSession) -> list:
        return build_ordering_tools(session)
