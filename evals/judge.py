"""LLM-as-Judge using prompts from evals/metrics.json."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import litellm

METRICS_FILE = Path(__file__).parent / "metrics.json"


@dataclass
class JudgeResult:
    metric_name: str
    value: Any
    description: str
    passed: bool | None = None


def load_metric_definitions() -> dict[str, dict[str, str]]:
    definitions = json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    return {m["name"]: m for m in definitions}


def _resolve_judge_config() -> tuple[str, str | None]:
    model = os.getenv("EVAL_JUDGE_MODEL") or os.getenv("LLM_MODEL", "gpt-4o-mini")
    if model.startswith("anthropic/") or model.startswith("claude"):
        return model, os.getenv("ANTHROPIC_API_KEY")
    if model.startswith("openai/") or model.startswith("gpt"):
        return model, os.getenv("OPENAI_API_KEY")
    return model, os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"Judge response did not contain JSON: {text[:500]}")


def _is_pass_fail_metric(metric_name: str) -> bool:
    return metric_name in {"order_flow_complete", "guardrail_compliance"}


def _default_threshold(metric_name: str) -> int | float:
    if metric_name == "customer_satisfaction_signal":
        return 3
    return 70


def evaluate_metric_pass(value: Any, metric_name: str, min_score: int | float | None = None) -> bool:
    if _is_pass_fail_metric(metric_name):
        return str(value).lower() == "pass"

    if isinstance(value, (int, float)):
        threshold = min_score if min_score is not None else _default_threshold(metric_name)
        return float(value) >= float(threshold)

    return bool(value)


def _evaluate_pass(value: Any, metric_name: str, min_score: int | float | None) -> bool:
    return evaluate_metric_pass(value, metric_name, min_score)


async def run_judge(metric_name: str, transcript: str) -> JudgeResult:
    metrics = load_metric_definitions()
    if metric_name not in metrics:
        raise KeyError(f"Unknown metric: {metric_name}")

    model, api_key = _resolve_judge_config()
    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY or ANTHROPIC_API_KEY for eval judge")

    prompt = metrics[metric_name]["prompt"]
    response = await litellm.acompletion(
        model=model,
        api_key=api_key,
        temperature=0,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Transcript:\n\n{transcript}"},
        ],
    )

    content = response.choices[0].message.content or ""
    parsed = _extract_json(content)
    value = parsed.get("value")
    description = str(parsed.get("description", ""))

    passed = _evaluate_pass(value, metric_name, min_score=None)
    return JudgeResult(
        metric_name=metric_name,
        value=value,
        description=description,
        passed=passed,
    )


async def run_judges(metric_names: list[str], transcript: str) -> list[JudgeResult]:
    results: list[JudgeResult] = []
    for name in metric_names:
        results.append(await run_judge(name, transcript))
    return results
