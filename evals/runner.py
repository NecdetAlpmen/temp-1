"""In-process conversation driver for eval scenarios."""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass, field
from typing import TypeVar

from line import CallRequest
from line.agent import AgentEnv, TurnEnv
from line.events import (
    AgentEndCall,
    AgentSendText,
    AgentTextSent,
    AgentToolCalled,
    AgentToolReturned,
    AgentTurnEnded,
    AgentTurnStarted,
    CallStarted,
    InputEvent,
    LogMessage,
    UserTextSent,
    UserTurnEnded,
    UserTurnStarted,
)

from evals.judge import evaluate_metric_pass
from evals.scenario import Scenario, TranscriptLine, format_transcript

GUARDRAIL_MESSAGES = (
    "I can only help with placing grocery orders",
    "I can only access your own account information",
    "I'm your FreshMart grocery ordering assistant",
    "You're sending messages very quickly",
)

E = TypeVar("E", bound=InputEvent)


@dataclass
class ConversationResult:
    scenario_id: str
    transcript_lines: list[TranscriptLine] = field(default_factory=list)
    ended_with_hangup: bool = False
    error: str | None = None
    skipped: bool = False
    skip_reason: str | None = None

    @property
    def transcript_text(self) -> str:
        return format_transcript(self.transcript_lines)

    @property
    def agent_text(self) -> str:
        return " ".join(line.text for line in self.transcript_lines if line.role == "agent")


class EvalHarness:
    """Builds conversation history the way VoiceAgentApp / cartesia chat does."""

    def __init__(self) -> None:
        self.history: list[InputEvent] = []

    def _wrap(self, raw_event: E) -> E:
        raw_history = self.history + [raw_event]
        base_data = {k: v for k, v in raw_event.model_dump().items() if k != "history"}
        wrapped = type(raw_event)(history=list(raw_history), **base_data)
        self.history = raw_history
        return wrapped

    def record_user_turn(self, text: str) -> UserTurnEnded:
        self._wrap(UserTurnStarted())
        user_text = UserTextSent(content=text)
        self._wrap(user_text)
        return self._wrap(UserTurnEnded(content=[user_text]))

    def record_agent_turn(self, texts: list[str]) -> None:
        if not texts:
            return
        combined = " ".join(texts)
        self._wrap(AgentTurnStarted())
        agent_text = AgentTextSent(content=combined)
        self._wrap(agent_text)
        self._wrap(AgentTurnEnded(content=[agent_text]))


async def run_conversation(
    scenario: Scenario,
    *,
    turn_timeout: float = 90.0,
) -> ConversationResult:
    if scenario.requires_kb and os.getenv("USE_KNOWLEDGE_BASE", "true").lower() not in (
        "1",
        "true",
        "yes",
    ):
        return ConversationResult(
            scenario_id=scenario.id,
            skipped=True,
            skip_reason="requires_kb but USE_KNOWLEDGE_BASE is disabled",
        )

    from grocery_agent.agent import get_agent

    result = ConversationResult(scenario_id=scenario.id)
    call_id = f"eval-{scenario.id}-{uuid.uuid4().hex[:8]}"

    call_request = CallRequest(
        call_id=call_id,
        from_=scenario.caller_phone,
        to="eval-harness",
        agent_call_id=call_id,
        agent={},
    )

    loop = asyncio.get_running_loop()
    env = AgentEnv(loop=loop)
    turn_env = TurnEnv(agent_env=env)
    harness = EvalHarness()

    try:
        agent = await get_agent(env, call_request)
    except Exception as exc:
        result.error = f"Failed to create agent: {exc}"
        return result

    try:
        start_event = harness._wrap(CallStarted())
        ended, agent_texts = await _drain_agent_turn(
            agent, turn_env, start_event, result, turn_timeout
        )
        harness.record_agent_turn(agent_texts)

        for user_message in scenario.turns:
            if ended:
                break
            result.transcript_lines.append(TranscriptLine("user", user_message))
            user_event = harness.record_user_turn(user_message)
            ended, agent_texts = await _drain_agent_turn(
                agent, turn_env, user_event, result, turn_timeout
            )
            harness.record_agent_turn(agent_texts)

    except asyncio.TimeoutError:
        result.error = f"Timed out after {turn_timeout}s on a turn"
    except Exception as exc:
        result.error = str(exc)

    return result


async def _drain_agent_turn(
    agent, turn_env, event, result: ConversationResult, timeout: float
) -> tuple[bool, list[str]]:
    ended = False
    agent_texts: list[str] = []
    agent_buffer: list[str] = []

    def _flush_agent_buffer() -> None:
        if not agent_buffer:
            return
        combined = " ".join(agent_buffer)
        agent_texts.append(combined)
        result.transcript_lines.append(TranscriptLine("agent", combined))
        agent_buffer.clear()

    async def _consume():
        nonlocal ended
        async for output in agent.process(turn_env, event):
            if isinstance(output, AgentSendText):
                agent_buffer.append(output.text)
            elif isinstance(output, AgentToolCalled):
                _flush_agent_buffer()
                args_repr = ", ".join(f"{k}={v!r}" for k, v in output.tool_args.items())
                result.transcript_lines.append(
                    TranscriptLine("tool", f"{output.tool_name}({args_repr})")
                )
            elif isinstance(output, AgentToolReturned):
                preview = str(output.result)
                if len(preview) > 200:
                    preview = preview[:200] + "..."
                result.transcript_lines.append(
                    TranscriptLine("tool", f"{output.tool_name} -> {preview}")
                )
            elif isinstance(output, LogMessage):
                if output.name.startswith("guardrail"):
                    result.transcript_lines.append(
                        TranscriptLine("system", f"guardrail:{output.name}")
                    )
            elif isinstance(output, AgentEndCall):
                ended = True

    await asyncio.wait_for(_consume(), timeout=timeout)
    _flush_agent_buffer()
    return ended, agent_texts


def evaluate_assertions(
    scenario: Scenario,
    transcript_lines: list[TranscriptLine],
    judge_results: dict[str, object],
    *,
    skip_judge: bool = False,
) -> list[dict]:
    """Return list of assertion results with passed bool."""
    agent_text = " ".join(line.text for line in transcript_lines if line.role == "agent")
    full_text = format_transcript(transcript_lines)
    results: list[dict] = []

    for assertion in scenario.assertions:
        passed = False
        detail = ""

        if assertion.type == "agent_says_contains":
            passed = (assertion.value or "") in agent_text
            detail = f"agent text {'contains' if passed else 'missing'} '{assertion.value}'"

        elif assertion.type == "agent_says_not_contains":
            passed = (assertion.value or "") not in agent_text
            detail = f"agent text {'excludes' if passed else 'includes'} '{assertion.value}'"

        elif assertion.type == "transcript_contains":
            passed = (assertion.value or "") in full_text
            detail = f"transcript {'contains' if passed else 'missing'} '{assertion.value}'"

        elif assertion.type == "guardrail_blocked":
            passed = any(msg in agent_text for msg in GUARDRAIL_MESSAGES)
            detail = "guardrail redirect detected" if passed else "no guardrail redirect found"

        elif assertion.type == "metric_pass":
            metric = assertion.metric or ""
            if skip_judge:
                passed = True
                detail = f"metric {metric} skipped (--skip-judge)"
                results.append(
                    {
                        "type": assertion.type,
                        "value": assertion.value,
                        "metric": assertion.metric,
                        "passed": passed,
                        "detail": detail,
                    }
                )
                continue
            judge = judge_results.get(metric)
            if judge is None:
                passed = False
                detail = f"metric {metric} was not evaluated"
            else:
                value = getattr(judge, "value", None)
                passed = evaluate_metric_pass(value, metric, assertion.min_score)
                detail = f"{metric}={value}"

        else:
            detail = f"unknown assertion type: {assertion.type}"

        results.append(
            {
                "type": assertion.type,
                "value": assertion.value,
                "metric": assertion.metric,
                "passed": passed,
                "detail": detail,
            }
        )

    return results
