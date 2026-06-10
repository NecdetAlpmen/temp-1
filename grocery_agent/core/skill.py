"""Skill protocol for composable voice agent capabilities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from grocery_agent.skills.ordering.basket import CallSession


@runtime_checkable
class Skill(Protocol):
    """A composable domain capability: prompt guidance + tools."""

    name: str

    def prompt_section(self, session: CallSession) -> str:
        """Return markdown/text appended to the system prompt."""
        ...

    def build_tools(self, session: CallSession) -> list:
        """Return Cartesia tools for this skill."""
        ...
