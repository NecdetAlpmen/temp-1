"""Load and validate eval scenario definitions from YAML files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SCENARIOS_DIR = Path(__file__).parent / "scenarios"

VALID_TAGS = {
    "happy_path",
    "edge_case",
    "malicious",
    "guardrail",
    "checkout",
    "kb_optional",
    "ordering",
    "crm",
    "identity",
}


@dataclass
class Assertion:
    type: str
    value: str | None = None
    metric: str | None = None
    min_score: int | float | None = None
    speaker: str | None = None


@dataclass
class Scenario:
    id: str
    name: str
    tags: list[str]
    turns: list[str]
    caller_phone: str = "+15551234567"
    requires_kb: bool = False
    metrics: list[str] = field(default_factory=list)
    assertions: list[Assertion] = field(default_factory=list)
    source_file: str = ""

    def matches_tags(self, tags: set[str]) -> bool:
        if not tags:
            return True
        return bool(tags.intersection(self.tags))


@dataclass
class TranscriptLine:
    role: str
    text: str


def _parse_assertion(raw: dict[str, Any]) -> Assertion:
    return Assertion(
        type=raw["type"],
        value=raw.get("value"),
        metric=raw.get("metric"),
        min_score=raw.get("min_score"),
        speaker=raw.get("speaker"),
    )


def _parse_scenario(raw: dict[str, Any], source_file: str) -> Scenario:
    if "id" not in raw:
        raise ValueError(f"Scenario missing id in {source_file}")
    if "turns" not in raw or not raw["turns"]:
        raise ValueError(f"Scenario {raw['id']} missing turns in {source_file}")

    tags = raw.get("tags", [])
    unknown = set(tags) - VALID_TAGS
    if unknown:
        raise ValueError(f"Scenario {raw['id']} has unknown tags: {unknown}")

    assertions = [_parse_assertion(a) for a in raw.get("assertions", [])]

    return Scenario(
        id=raw["id"],
        name=raw.get("name", raw["id"]),
        tags=tags,
        turns=[str(t) for t in raw["turns"]],
        caller_phone=raw.get("caller_phone", "+15551234567"),
        requires_kb=bool(raw.get("requires_kb", False)),
        metrics=list(raw.get("metrics", [])),
        assertions=assertions,
        source_file=source_file,
    )


def load_scenarios(
    scenarios_dir: Path | None = None,
    *,
    scenario_ids: set[str] | None = None,
    tags: set[str] | None = None,
) -> list[Scenario]:
    root = scenarios_dir or SCENARIOS_DIR
    if not root.exists():
        return []

    scenarios: list[Scenario] = []
    for path in sorted(root.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not raw:
            continue
        scenario = _parse_scenario(raw, path.name)
        if scenario_ids and scenario.id not in scenario_ids:
            continue
        if tags and not scenario.matches_tags(tags):
            continue
        scenarios.append(scenario)

    return scenarios


def format_transcript(lines: list[TranscriptLine]) -> str:
    parts: list[str] = []
    for line in lines:
        label = line.role.capitalize()
        if line.role == "tool":
            label = "Tool"
        parts.append(f"{label}: {line.text}")
    return "\n".join(parts)
