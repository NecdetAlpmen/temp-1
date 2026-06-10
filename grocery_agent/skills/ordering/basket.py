"""Per-call basket and order session state."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional
import uuid

from grocery_agent.skills.crm.store import Customer
from grocery_agent.skills.ordering.catalog import GroceryItem, ItemCatalog


@dataclass
class BasketLine:
    sku: str
    name: str
    quantity: int
    unit_price: float
    unit: str

    @property
    def line_total(self) -> float:
        return round(self.quantity * self.unit_price, 2)


@dataclass
class CallSession:
    """Mutable state for a single phone call / chat session."""

    call_id: str
    caller_phone: str
    catalog: ItemCatalog
    customer: Optional[Customer] = None
    identity_verified: bool = False
    lines: Dict[str, BasketLine] = field(default_factory=dict)
    delivery_window: Optional[str] = None
    payment_method: Optional[str] = None
    confirmed: bool = False
    order_id: Optional[str] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    _basket_version: int = field(default=0, repr=False)
    _status_read_version: int = field(default=0, repr=False)
    _tool_chain: list[str] = field(default_factory=list, repr=False)
    last_user_message: str = ""

    def reset_tool_chain(self) -> None:
        self._tool_chain.clear()

    def note_tool(self, name: str) -> None:
        self._tool_chain.append(name)

    @property
    def item_count(self) -> int:
        return sum(line.quantity for line in self.lines.values())

    @property
    def subtotal(self) -> float:
        return round(sum(line.line_total for line in self.lines.values()), 2)

    @property
    def basket_status_current(self) -> bool:
        return self._status_read_version >= self._basket_version

    def mark_basket_status_read(self) -> None:
        self._status_read_version = self._basket_version

    def _touch_basket(self) -> None:
        self._basket_version += 1

    def add_item(self, item: GroceryItem, quantity: int = 1) -> str:
        if quantity < 1:
            return "Quantity must be at least 1."
        if not item.in_stock:
            return f"Sorry, {item.name} is currently out of stock."

        existing = self.lines.get(item.sku)
        if existing:
            existing.quantity += quantity
        else:
            self.lines[item.sku] = BasketLine(
                sku=item.sku,
                name=item.name,
                quantity=quantity,
                unit_price=item.price,
                unit=item.unit,
            )
        line = self.lines[item.sku]
        self._touch_basket()
        return (
            f"Added {quantity} x {item.name} ({item.unit}) at ${item.price:.2f} each. "
            f"Basket now has {self.item_count} items, subtotal ${self.subtotal:.2f}."
        )

    def remove_item(self, item_name: str, quantity: Optional[int] = None) -> str:
        item = self.catalog.find_by_name(item_name)
        if not item:
            return f"I couldn't find '{item_name}' in your basket or our catalog."

        line = self.lines.get(item.sku)
        if not line:
            return f"{item.name} is not in your basket."

        if quantity is None or quantity >= line.quantity:
            del self.lines[item.sku]
            self._touch_basket()
            return f"Removed all {item.name} from your basket. Subtotal is now ${self.subtotal:.2f}."

        line.quantity -= quantity
        self._touch_basket()
        return f"Removed {quantity} x {item.name}. Subtotal is now ${self.subtotal:.2f}."

    def status(self) -> str:
        if not self.lines:
            return "Your basket is empty."

        parts = [f"Basket ({self.item_count} items, subtotal ${self.subtotal:.2f}):"]
        for line in self.lines.values():
            parts.append(
                f"- {line.quantity} x {line.name} ({line.unit}) @ ${line.unit_price:.2f} = ${line.line_total:.2f}"
            )
        if self.delivery_window:
            parts.append(f"Delivery window: {self.delivery_window}")
        if self.payment_method:
            parts.append(f"Payment method: {self.payment_method}")
        return "\n".join(parts)

    def confirm(self, delivery_window: str, payment_method: str) -> str:
        if not self.lines:
            return "Your basket is empty — add items before confirming."
        if self.customer is None:
            return "Customer identity must be verified before confirming an order."

        self.delivery_window = delivery_window
        self.payment_method = payment_method
        self.confirmed = True
        self.order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

        summary = [
            f"Order {self.order_id} confirmed for {self.customer.name}.",
            self.status(),
            f"Total: ${self.subtotal:.2f}",
            f"Deliver to: {self.customer.address}",
            f"Delivery: {delivery_window}",
            f"Payment: {payment_method}",
        ]
        return "\n".join(summary)
