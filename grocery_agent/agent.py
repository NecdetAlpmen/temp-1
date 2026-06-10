"""Thin composer: assembles skills into a FreshMart voice agent."""

from __future__ import annotations

import logging
import os

from line import CallRequest
from line.llm_agent import LlmAgent, LlmConfig, end_call, transfer_call
from line.voice_agent_app import AgentEnv, PreCallResult, VoiceAgentApp

from grocery_agent.core.guardrails import GuardrailsAgent
from grocery_agent.core.skill import Skill
from grocery_agent.core.utils import format_phone_e164
from grocery_agent.skills.crm.skill import CrmSkill
from grocery_agent.skills.crm.store import CRMStore
from grocery_agent.skills.ordering.basket import CallSession
from grocery_agent.skills.ordering.catalog import ItemCatalog
from grocery_agent.skills.ordering.skill import OrderingSkill
from grocery_agent.skills.post_call.skill import PostCallSkill

_logger = logging.getLogger(__name__)


def _validate_call_session_schema() -> None:
    """Fail fast if a partial deploy left an outdated CallSession dataclass."""
    import dataclasses

    field_names = {f.name for f in dataclasses.fields(CallSession)}
    required = {"caller_phone", "identity_verified"}
    missing = required - field_names
    if missing:
        raise RuntimeError(
            "CallSession is outdated (missing fields: "
            f"{sorted(missing)}). Sync or redeploy the full agent — especially "
            "grocery_agent/skills/ordering/basket.py and CRM/ordering skill files."
        )


_validate_call_session_schema()

_crm = CRMStore()
_catalog = ItemCatalog()

_BASE_PROMPT = """You are FreshMart's friendly phone ordering assistant for an online grocery store.

Your job is to help the caller build a grocery basket, review it, and place a delivery order.

## General rules
- Be concise and natural — this is a phone call, not a chat app. Avoid repeating information already stated.
- Never invent items, prices, or customer data — always use tools.
- Every caller must verify their name and phone number on file before you take orders or share account details.
- If you cannot help, offer to transfer to a human agent via transfer_call.
- Stay focused on grocery ordering only.
"""


def _resolve_llm_config() -> tuple[str, str | None]:
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    if model.startswith("anthropic/") or model.startswith("claude"):
        return model, os.getenv("ANTHROPIC_API_KEY")
    if model.startswith("openai/") or model.startswith("gpt"):
        return model, os.getenv("OPENAI_API_KEY")
    return model, os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")


def build_skills() -> list[Skill]:
    return [
        CrmSkill(_crm),
        OrderingSkill(),
        PostCallSkill(),
    ]


def build_system_prompt(session: CallSession, skills: list[Skill]) -> str:
    sections = [_BASE_PROMPT] + [skill.prompt_section(session) for skill in skills]
    return "\n\n".join(sections)


def build_introduction() -> str:
    return (
        "Hello, and welcome to FreshMart! "
        "Before we can take your order, I need to verify your account. "
        "May I have your full name and the phone number on your account?"
    )


def build_tools(session: CallSession, skills: list[Skill]) -> list:
    tools: list = []
    for skill in skills:
        tools.extend(skill.build_tools(session))
    return tools


async def pre_call_handler(call_request: CallRequest) -> PreCallResult:
    phone = format_phone_e164(call_request.from_ or "unknown")
    return PreCallResult(
        metadata={"caller_phone": phone},
        config={
            "tts": {"model": "sonic-3.5", "language": "en"},
            "stt": {"language": "en"},
        },
    )


async def get_agent(env: AgentEnv, call_request: CallRequest):
    phone = format_phone_e164(call_request.from_ or "unknown")
    session = CallSession(
        call_id=call_request.call_id,
        caller_phone=phone,
        catalog=_catalog,
    )

    model, api_key = _resolve_llm_config()
    if not api_key:
        _logger.error("Missing OPENAI_API_KEY or ANTHROPIC_API_KEY — cannot start agent")
        raise RuntimeError(
            "Set OPENAI_API_KEY (or ANTHROPIC_API_KEY with LLM_MODEL) in your environment."
        )

    skills = build_skills()
    end_call_tool = end_call(
        description="""Ends the call and disconnects.

Call ONLY when ALL of the following are true:
- The order is confirmed OR the customer clearly does not want to order.
- You have thanked the customer.
- The satisfaction survey is complete OR the customer declined it.
- The customer says goodbye or has no further questions.

Do NOT call if the basket is mid-order and unconfirmed, or if the customer might still want to add items."""
    )

    tools = build_tools(session, skills) + [transfer_call, end_call_tool]

    inner = LlmAgent(
        model=model,
        api_key=api_key,
        tools=tools,
        config=LlmConfig(
            system_prompt=build_system_prompt(session, skills),
            introduction=build_introduction(),
            temperature=0.4,
        ),
    )

    return GuardrailsAgent(inner, customer_phone=phone, session=session)


app = VoiceAgentApp(get_agent=get_agent, pre_call_handler=pre_call_handler)
