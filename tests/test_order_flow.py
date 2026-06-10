"""Unit tests for CRM, catalog, and basket logic."""

import asyncio

from line import CallRequest

from grocery_agent.agent import get_agent, pre_call_handler
from grocery_agent.skills.crm.store import CRMStore
from grocery_agent.skills.ordering.basket import CallSession
from grocery_agent.skills.ordering.catalog import ItemCatalog


def test_crm_lookup_known_customer():
    crm = CRMStore()
    customer = crm.lookup("+1 (555) 123-4567")
    assert customer is not None
    assert customer.name == "Jane Smith"
    assert "4242" in customer.payment_method


def test_crm_lookup_unknown_returns_none():
    crm = CRMStore()
    assert crm.lookup("+15559998888") is None


def test_crm_verify_matching_name_and_phone():
    crm = CRMStore()
    customer = crm.verify("Jane Smith", "555-123-4567")
    assert customer is not None
    assert customer.name == "Jane Smith"


def test_crm_verify_first_name_only():
    crm = CRMStore()
    customer = crm.verify("Jane", "+15551234567")
    assert customer is not None
    assert customer.name == "Jane Smith"


def test_crm_verify_wrong_name_returns_none():
    crm = CRMStore()
    assert crm.verify("John Doe", "+15551234567") is None


def test_crm_verify_unknown_phone_returns_none():
    crm = CRMStore()
    assert crm.verify("Jane Smith", "+15559998888") is None


def test_pre_call_handler_accepts_any_phone():
    async def _run():
        result = await pre_call_handler(
            CallRequest(
                call_id="test",
                from_="+15559998888",
                to="+18005551234",
                agent_call_id="test",
                agent={},
            )
        )
        assert result is not None
        assert result.metadata["caller_phone"] == "+15559998888"

    asyncio.run(_run())


def test_get_agent_accepts_unregistered_caller_phone(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    async def _run():
        agent = await get_agent(
            None,
            CallRequest(
                call_id="test-unregistered",
                from_="+15559998888",
                to="+18005551234",
                agent_call_id="test-unregistered",
                agent={},
            ),
        )
        assert agent is not None
        assert agent.session is not None
        assert not agent.session.identity_verified
        assert agent.session.customer is None

    asyncio.run(_run())


def test_catalog_search_fuzzy():
    catalog = ItemCatalog()
    results = catalog.search("milk")
    assert any("Milk" in item.name for item in results)


def test_catalog_find_by_name():
    catalog = ItemCatalog()
    item = catalog.find_by_name("bananas")
    assert item is not None
    assert item.price == 0.59


def _verified_session(catalog: ItemCatalog, phone: str = "+15551234567") -> CallSession:
    crm = CRMStore()
    customer = crm.lookup(phone)
    assert customer is not None
    return CallSession(
        call_id="test-call",
        caller_phone=phone,
        customer=customer,
        identity_verified=True,
        catalog=catalog,
    )


def test_basket_add_remove_confirm():
    catalog = ItemCatalog()
    session = _verified_session(catalog)

    milk = catalog.find_by_name("Organic Whole Milk")
    bread = catalog.find_by_name("Sourdough Bread")
    assert milk and bread

    session.add_item(milk, 2)
    session.add_item(bread, 1)
    assert session.item_count == 3
    assert session.subtotal == round(2 * milk.price + bread.price, 2)

    session.remove_item("Organic Whole Milk", 1)
    assert session.item_count == 2

    result = session.confirm("Tomorrow, 10 AM to 12 PM", "Visa ending in 4242")
    assert session.confirmed
    assert session.order_id
    assert "confirmed" in result.lower()


def test_out_of_stock_item():
    catalog = ItemCatalog()
    avocados = catalog.find_by_name("Organic Avocados")
    assert avocados is not None
    assert not avocados.in_stock

    session = _verified_session(catalog)
    session.call_id = "test-call-3"
    msg = session.add_item(avocados, 1)
    assert "out of stock" in msg.lower()
