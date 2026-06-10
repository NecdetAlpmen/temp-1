"""Format and persist eval run reports."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class ScenarioReport:
    scenario_id: str
    name: str
    tags: list[str]
    status: str
    skipped: bool = False
    skip_reason: str | None = None
    error: str | None = None
    transcript: str = ""
    assertions: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    passed: bool = False


@dataclass
class EvalReport:
    started_at: str
    finished_at: str = ""
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    scenarios: list[ScenarioReport] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "summary": {
                "total": self.total,
                "passed": self.passed,
                "failed": self.failed,
                "skipped": self.skipped,
            },
            "scenarios": [asdict(s) for s in self.scenarios],
        }


def print_summary(report: EvalReport) -> None:
    print(f"\n{'=' * 60}")
    print("FreshMart Eval Report")
    print(f"{'=' * 60}")
    print(f"Total: {report.total}  Passed: {report.passed}  Failed: {report.failed}  Skipped: {report.skipped}")
    print()

    for scenario in report.scenarios:
        icon = {"PASS": "+", "FAIL": "x", "SKIP": "-", "ERROR": "!"}.get(scenario.status, "?")
        print(f"[{icon}] {scenario.scenario_id} — {scenario.name} ({scenario.status})")
        if scenario.skip_reason:
            print(f"    skip: {scenario.skip_reason}")
        if scenario.error:
            print(f"    error: {scenario.error}")
        for assertion in scenario.assertions:
            mark = "ok" if assertion.get("passed") else "FAIL"
            print(f"    assert [{mark}] {assertion.get('detail', assertion.get('type'))}")
        for metric in scenario.metrics:
            mark = "ok" if metric.get("passed") else "FAIL"
            print(f"    judge [{mark}] {metric.get('name')}={metric.get('value')} — {metric.get('description', '')[:80]}")
    print()


def save_report(report: EvalReport, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    print(f"Report saved to {output_path}")


def new_report() -> EvalReport:
    return EvalReport(started_at=datetime.now(timezone.utc).isoformat())
