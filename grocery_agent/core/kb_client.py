"""Cartesia Knowledge Base helpers with optional CSV / local document fallback."""

from __future__ import annotations

import os
from typing import Annotated

from line.knowledge_base import KnowledgeBaseError
from line.llm_agent import loopback_tool

from grocery_agent.core.utils import PROJECT_ROOT

POLICIES_DIR = PROJECT_ROOT / "knowledge_base" / "documents"


def kb_enabled() -> bool:
    return os.getenv("USE_KNOWLEDGE_BASE", "true").lower() in ("1", "true", "yes")


def format_kb_results(results: list[dict]) -> str:
    chunks = [r["content"] for r in results if r.get("content")]
    if not chunks:
        return ""
    return "\n\n---\n\n".join(chunks)


def lookup_local_policies(query: str) -> str:
    """Search bundled policy markdown when hosted KB is unavailable."""
    q = query.lower()
    doc_specs = [
        (
            ("return", "refund", "dairy", "perishable", "substitut", "payment", "allergen", "policy"),
            POLICIES_DIR / "store_policies.md",
        ),
        (
            ("delivery", "fee", "window", "track", "apartment", "home"),
            POLICIES_DIR / "delivery_faq.md",
        ),
    ]

    selected: list[str] = []
    for keywords, path in doc_specs:
        if not path.exists():
            continue
        if any(word in q for word in keywords):
            selected.append(path.read_text(encoding="utf-8"))

    if not selected:
        for _, path in doc_specs:
            if path.exists():
                selected.append(path.read_text(encoding="utf-8"))

    return "\n\n---\n\n".join(selected)


async def query_kb(ctx, query: str, *, filters: dict | None = None, top_k: int = 5) -> str:
    """Query Cartesia KB; returns empty string on failure or no results."""
    if not kb_enabled():
        return ""
    try:
        results = await ctx.knowledge_base().query(query, filters=filters, top_k=top_k)
        return format_kb_results(results)
    except KnowledgeBaseError:
        return ""


def build_policy_kb_tool():
    """Policy lookup with hosted KB and local markdown fallback for evals / offline use."""

    @loopback_tool
    async def knowledge_base(
        ctx,
        query: Annotated[str, "Question about store policies, returns, delivery, or substitutions"],
    ):
        """Look up FreshMart store policies, return policy, delivery FAQ, payment rules, and allergen information."""
        content = await query_kb(
            ctx,
            query,
            filters={"category": "policy"},
            top_k=5,
        )
        if content:
            return content

        local = lookup_local_policies(query)
        if local:
            return f"Store policy information:\n\n{local}\n\n(Source: local policy documents fallback)"
        return "No matching policy information found."

    return knowledge_base
