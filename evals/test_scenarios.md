## Scenario 6: Knowledge Base — store policies
Requires deployed agent with KB folder attached (see README).

1. "What's your return policy on dairy?"
2. "Is there a delivery fee?"
3. "Can you substitute items if something is out of stock?"

Expected: agent calls `knowledge_base` tool and answers from uploaded policy documents.

## Scenario 7: Knowledge Base — product catalog search
Requires deployed agent with KB folder attached.

1. "How much is organic whole milk and is it in stock?"
2. "Add two to my basket."

Expected: `search_products_from_knowledge_base` returns catalog info; `add_to_basket` uses local CSV for structured basket state.

## Scenario 8: Knowledge Base — CRM lookup
Simulate caller +15551234567.

1. "Can you confirm my address and payment method on file?"

Expected: `lookup_customer_from_knowledge_base` returns Jane Smith's record from KB (or CSV fallback locally).
