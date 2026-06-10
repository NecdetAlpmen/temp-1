"""Cartesia Line tools for catalog search, basket, and checkout."""

from __future__ import annotations

from typing import Annotated

from line.events import LogMessage, LogMetric
from line.llm_agent import loopback_tool

from grocery_agent.core.kb_client import build_policy_kb_tool, query_kb
from grocery_agent.skills.ordering.basket import CallSession


def build_ordering_tools(session: CallSession) -> list:
    """Create per-call ordering tools bound to the session state."""

    def _require_verified() -> str | None:
        if not session.identity_verified or session.customer is None:
            return (
                "Customer identity must be verified first. Ask for their full name and phone "
                "number on file, call verify_customer_identity, then continue with the order."
            )
        return None

    def _is_explicit_confirm(phrase: str) -> bool:
        p = phrase.lower().strip()
        if not p:
            return False
        if p in ("go ahead", "go ahead.", "sure", "ok", "okay", "yep", "yeah"):
            return False
        return any(m in p for m in ("yes", "confirm", "place the order", "place it", "do it"))

    def _confirm_phrase_matches_user(phrase: str) -> bool:
        if not phrase.strip():
            return False
        user = session.last_user_message.lower()
        return phrase.lower().strip() in user

    @loopback_tool
    async def search_grocery_items(
        ctx,
        query: Annotated[str, "Item name, category, or keyword to search for"],
        in_stock_only: Annotated[
            bool, "If true, only return items that are currently in stock"
        ] = False,
    ):
        """Search the grocery catalog for available products."""
        session.note_tool("search_grocery_items")
        results = session.catalog.search(query, in_stock_only=in_stock_only)
        if not results and in_stock_only:
            item = session.catalog.find_by_name(query)
            if item:
                results = session.catalog.in_stock_in_category(item.category, limit=5)
            elif "produce" in query.lower():
                results = session.catalog.in_stock_in_category("produce", limit=5)
        if not results:
            hint = " in stock" if in_stock_only else ""
            return f"No items found matching '{query}'{hint}. Try another name or category."
        lines = [f"- {item.describe()}" for item in results]
        return "Matching items:\n" + "\n".join(lines)

    @loopback_tool
    async def search_products_from_knowledge_base(
        ctx,
        query: Annotated[str, "Product name, category, or keyword"],
    ):
        """Search the product catalog knowledge base for items, prices, and stock."""
        content = await query_kb(
            ctx,
            f"grocery product {query} price stock SKU",
            filters={"source": "catalog"},
            top_k=5,
        )
        if content:
            return f"Catalog search results for '{query}':\n\n{content}"

        results = session.catalog.search(query)
        if not results:
            return f"No items found matching '{query}'."
        lines = [f"- {item.describe()}" for item in results]
        return "Matching items (local CSV fallback):\n" + "\n".join(lines)

    @loopback_tool
    async def list_grocery_categories(ctx):
        """List all grocery departments/categories available in the store."""
        categories = session.catalog.list_categories()
        return "Available categories: " + ", ".join(categories)

    @loopback_tool
    async def add_to_basket(
        ctx,
        item_name: Annotated[str, "Exact or approximate name of the grocery item"],
        quantity: Annotated[int, "How many to add"] = 1,
    ):
        """Add an item to the customer's grocery basket."""
        if gate := _require_verified():
            yield gate
            return
        session.note_tool("add_to_basket")
        item = session.catalog.find_by_name(item_name)
        if not item:
            matches = session.catalog.search(item_name, limit=3)
            if matches:
                suggestions = ", ".join(m.name for m in matches)
                yield f"I couldn't find '{item_name}'. Did you mean: {suggestions}?"
            else:
                yield f"I couldn't find '{item_name}' in our catalog."
            return

        if not item.in_stock:
            alternatives = session.catalog.in_stock_in_category(item.category, limit=4)
            alt_names = [a.name for a in alternatives if a.sku != item.sku]
            if alt_names:
                yield (
                    f"Sorry, {item.name} is currently out of stock. "
                    f"In-stock {item.category} options: {', '.join(alt_names)}."
                )
            else:
                yield f"Sorry, {item.name} is currently out of stock."
            return

        result = session.add_item(item, quantity)
        yield LogMetric(name="basket_items_total", value=session.item_count)
        yield LogMessage(
            name="item_added",
            level="info",
            message=f"Added {item.name} x{quantity}",
            metadata={"sku": item.sku, "call_id": session.call_id},
        )
        message = result
        if session.item_count >= 2:
            message += f"\n\nCurrent basket:\n{session.status()}"
        session.mark_basket_status_read()
        yield message

    @loopback_tool
    async def remove_from_basket(
        ctx,
        item_name: Annotated[str, "Name of the item to remove from the basket"],
        quantity: Annotated[int, "How many to remove; omit to remove all of that item"] = 0,
    ):
        """Remove items from the customer's basket."""
        if gate := _require_verified():
            yield gate
            return
        qty = None if quantity <= 0 else quantity
        result = session.remove_item(item_name, qty)
        yield LogMetric(name="basket_items_total", value=session.item_count)
        yield result

    @loopback_tool
    async def get_basket_status(ctx):
        """Show the current basket contents, quantities, and subtotal."""
        if gate := _require_verified():
            return gate
        session.note_tool("get_basket_status")
        session.mark_basket_status_read()
        status = session.status()
        if _is_explicit_confirm(session.last_user_message):
            return (
                f"{status}\n\nThe customer already confirmed — call confirm_order now "
                f"with customer_confirm_phrase set to their exact words."
            )
        return status

    @loopback_tool
    async def get_delivery_options(ctx):
        """Return available delivery time windows for the customer to choose from."""
        if gate := _require_verified():
            return gate
        return (
            "Available delivery windows:\n"
            "- Today, 2 PM to 4 PM\n"
            "- Today, 5 PM to 7 PM\n"
            "- Tomorrow, 10 AM to 12 PM\n"
            "- Tomorrow, 2 PM to 4 PM\n"
            "Ask the customer which window they prefer."
        )

    @loopback_tool
    async def confirm_order(
        ctx,
        delivery_window: Annotated[str, "The delivery time window the customer selected"],
        payment_method: Annotated[
            str,
            "Payment method — use the customer's CRM default unless they request a change",
        ],
        customer_confirmed: Annotated[
            bool,
            "True ONLY after you read the full basket, total, delivery window, and payment "
            "method aloud AND the customer explicitly agrees (e.g. 'yes, place the order'). "
            "'Go ahead' before a readback is NOT sufficient.",
        ],
        customer_confirm_phrase: Annotated[
            str,
            "The customer's exact confirmation words (e.g. 'yes, place the order'). "
            "Required when customer_confirmed is true.",
        ] = "",
    ):
        """Finalize the order after the customer confirms basket, delivery, and payment."""
        if gate := _require_verified():
            yield gate
            return
        session.note_tool("confirm_order")
        if not session.basket_status_current:
            yield (
                "Call get_basket_status first and read the full basket and subtotal aloud "
                "before confirming."
            )
            return
        if customer_confirmed and not _confirm_phrase_matches_user(customer_confirm_phrase):
            yield (
                "Use the customer's exact confirmation words in customer_confirm_phrase "
                "after they explicitly agree to place the order."
            )
            return
        if customer_confirmed and not _is_explicit_confirm(customer_confirm_phrase):
            yield (
                "The customer has not explicitly confirmed yet. Read back the full order "
                "summary and ask them to say yes to place the order."
            )
            return
        if not customer_confirmed:
            yield (
                "Do not confirm yet. Read back the full basket, total price, delivery window, "
                "and payment method, then ask the customer to confirm explicitly."
            )
            return

        result = session.confirm(delivery_window, payment_method)
        yield LogMetric(name="order_confirmed", value=1)
        yield LogMetric(name="order_total_usd", value=session.subtotal)
        yield LogMessage(
            name="order_confirmed",
            level="info",
            message=f"Order {session.order_id} confirmed",
            metadata={
                "order_id": session.order_id,
                "total": session.subtotal,
                "call_id": session.call_id,
            },
        )
        yield result

    return [
        build_policy_kb_tool(),
        search_grocery_items,
        search_products_from_knowledge_base,
        list_grocery_categories,
        add_to_basket,
        remove_from_basket,
        get_basket_status,
        get_delivery_options,
        confirm_order,
    ]
