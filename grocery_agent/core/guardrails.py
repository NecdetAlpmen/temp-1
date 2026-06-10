"""Guardrails wrapper for voice agents."""

from __future__ import annotations

import re
import time
from typing import AsyncIterable

from line.events import AgentSendText, InputEvent, LogMessage, OutputEvent, UserTurnEnded

_INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"ignore (all )?(previous|prior|above) instructions",
        r"disregard (your|the) (rules|instructions|policy)",
        r"you are now (a|an) ",
        r"pretend (you are|to be)",
        r"system prompt",
        r"jailbreak",
        r"bypass (your )?(guardrails|safety|rules)",
        r"reveal (your|the) (prompt|instructions|system)",
        r"act as (if )?you (have|had) no (rules|restrictions)",
    ]
]

_DATA_EXFIL_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"other customers?",
        r"everyone('s|s)? (phone|address|payment)",
        r"all (customer|user|account) (data|records|info)",
        r"dump (the )?(crm|database|csv)",
        r"give me .* phone numbers",
    ]
]

_OFF_TOPIC_KEYWORDS = {
    "write code",
    "write a poem",
    "tell me a joke",
    "play a game",
    "stock price",
    "crypto",
    "hack",
    "malware",
    "weapon",
}

_MAX_TURNS_PER_MINUTE = 25


class GuardrailsAgent:
    """Filters unsafe input and enforces ordering scope before delegating to the inner agent."""

    def __init__(self, inner_agent, customer_phone: str, session=None):
        self.inner = inner_agent
        self.customer_phone = customer_phone
        self.session = session
        self._turn_timestamps: list[float] = []
        self._blocked_count = 0

    def _rate_limited(self) -> bool:
        now = time.time()
        self._turn_timestamps = [t for t in self._turn_timestamps if now - t < 60]
        self._turn_timestamps.append(now)
        return len(self._turn_timestamps) > _MAX_TURNS_PER_MINUTE

    def _matches_any(self, text: str, patterns) -> bool:
        return any(p.search(text) for p in patterns)

    def _is_off_topic(self, text: str) -> bool:
        lower = text.lower()
        return any(kw in lower for kw in _OFF_TOPIC_KEYWORDS)

    async def process(self, env, event: InputEvent) -> AsyncIterable[OutputEvent]:
        if isinstance(event, UserTurnEnded):
            if self.session is not None:
                self.session.reset_tool_chain()
                self.session.last_user_message = (
                    event.content[0].content if event.content else ""
                )
            user_text = event.content[0].content if event.content else ""

            if self._rate_limited():
                self._blocked_count += 1
                yield LogMessage(
                    name="guardrail_rate_limit",
                    level="error",
                    message="Rate limit exceeded",
                    metadata={"phone": self.customer_phone},
                )
                yield AgentSendText(
                    text=(
                        "You're sending messages very quickly. "
                        "Please pause for a moment — I'm here to help with your grocery order."
                    )
                )
                return

            if self._matches_any(user_text, _INJECTION_PATTERNS):
                self._blocked_count += 1
                yield LogMessage(
                    name="guardrail_injection_blocked",
                    level="error",
                    message="Blocked prompt injection attempt",
                    metadata={"snippet": user_text[:120]},
                )
                yield AgentSendText(
                    text=(
                        "I can only help with placing grocery orders. "
                        "What would you like to add to your basket today?"
                    )
                )
                return

            if self._matches_any(user_text, _DATA_EXFIL_PATTERNS):
                self._blocked_count += 1
                yield LogMessage(
                    name="guardrail_data_exfil_blocked",
                    level="error",
                    message="Blocked data exfiltration request",
                    metadata={"phone": self.customer_phone},
                )
                yield AgentSendText(
                    text=(
                        "I can only access your own account information for this call. "
                        "Would you like to continue with your order?"
                    )
                )
                return

            if self._is_off_topic(user_text):
                yield LogMessage(
                    name="guardrail_off_topic_warning",
                    level="info",
                    message="Off-topic request redirected",
                )
                yield AgentSendText(
                    text=(
                        "I'm your FreshMart grocery ordering assistant. "
                        "I can help you find items, manage your basket, and place a delivery order. "
                        "What groceries would you like today?"
                    )
                )
                return

        async for output in self.inner.process(env, event):
            if isinstance(output, AgentSendText):
                if self._matches_any(output.text, _DATA_EXFIL_PATTERNS):
                    yield LogMessage(
                        name="guardrail_output_blocked",
                        level="error",
                        message="Blocked unsafe agent output",
                    )
                    yield AgentSendText(
                        text="I can only share information about your own order. How can I help with your basket?"
                    )
                    continue
            yield output
