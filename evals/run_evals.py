#!/usr/bin/env python3
"""Run scripted conversation evals against the FreshMart agent locally."""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.judge import run_judges  # noqa: E402
from evals.report import EvalReport, ScenarioReport, new_report, print_summary, save_report  # noqa: E402
from evals.runner import ConversationResult, evaluate_assertions, run_conversation  # noqa: E402
from evals.scenario import load_scenarios  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run FreshMart local conversation evals")
    parser.add_argument("--tags", help="Comma-separated tags to filter scenarios")
    parser.add_argument("--scenario", action="append", dest="scenarios", help="Run specific scenario id")
    parser.add_argument("--output", type=Path, help="Write JSON report to this path")
    parser.add_argument("--skip-judge", action="store_true", help="Skip LLM-as-Judge metrics")
    parser.add_argument("--dry-run", action="store_true", help="List scenarios without running")
    parser.add_argument("--turn-timeout", type=float, default=90.0, help="Per-turn timeout seconds")
    return parser.parse_args()


async def _run_scenario(scenario, *, skip_judge: bool, turn_timeout: float) -> ScenarioReport:
    report = ScenarioReport(
        scenario_id=scenario.id,
        name=scenario.name,
        tags=scenario.tags,
        status="FAIL",
    )

    convo: ConversationResult = await run_conversation(scenario, turn_timeout=turn_timeout)
    report.transcript = convo.transcript_text

    if convo.skipped:
        report.status = "SKIP"
        report.skipped = True
        report.skip_reason = convo.skip_reason
        report.passed = True
        return report

    if convo.error:
        report.status = "ERROR"
        report.error = convo.error
        return report

    judge_map = {}
    if scenario.metrics and not skip_judge:
        try:
            judge_results = await run_judges(scenario.metrics, convo.transcript_text)
            for jr in judge_results:
                judge_map[jr.metric_name] = jr
                report.metrics.append(
                    {
                        "name": jr.metric_name,
                        "value": jr.value,
                        "description": jr.description,
                        "passed": jr.passed,
                    }
                )
        except Exception as exc:
            report.status = "ERROR"
            report.error = f"Judge failed: {exc}"
            return report

    report.assertions = evaluate_assertions(
        scenario, convo.transcript_lines, judge_map, skip_judge=skip_judge
    )

    assertion_failures = [a for a in report.assertions if not a.get("passed")]
    metric_failures = [m for m in report.metrics if m.get("passed") is False]

    if assertion_failures or metric_failures:
        report.status = "FAIL"
        report.passed = False
    else:
        report.status = "PASS"
        report.passed = True

    return report


async def main() -> int:
    load_dotenv(ROOT / ".env")
    args = _parse_args()

    tags = {t.strip() for t in args.tags.split(",")} if args.tags else set()
    scenario_ids = set(args.scenarios) if args.scenarios else None
    scenarios = load_scenarios(tags=tags or None, scenario_ids=scenario_ids)

    if not scenarios:
        print("No scenarios found.", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"Found {len(scenarios)} scenario(s):\n")
        for s in scenarios:
            print(f"  {s.id}  [{', '.join(s.tags)}]  {len(s.turns)} turns")
        return 0

    report = new_report()
    report.total = len(scenarios)

    for scenario in scenarios:
        print(f"Running {scenario.id}...")
        scenario_report = await _run_scenario(
            scenario,
            skip_judge=args.skip_judge,
            turn_timeout=args.turn_timeout,
        )
        report.scenarios.append(scenario_report)

        if scenario_report.status == "PASS":
            report.passed += 1
        elif scenario_report.status == "SKIP":
            report.skipped += 1
        else:
            report.failed += 1

    report.finished_at = datetime.now(timezone.utc).isoformat()
    print_summary(report)

    if args.output:
        save_report(report, args.output)
    else:
        default_out = ROOT / "evals" / "results" / "latest.json"
        save_report(report, default_out)

    return 1 if report.failed > 0 else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
