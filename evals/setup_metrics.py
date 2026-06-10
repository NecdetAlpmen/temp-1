#!/usr/bin/env python3
"""
Create Cartesia Line LLM-as-a-Judge metrics from evals/metrics.json.

Requires CARTESIA_API_KEY in the environment.

Usage:
    python evals/setup_metrics.py
    python evals/setup_metrics.py --agent-id <your-agent-id>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

try:
    import httpx
except ImportError:
    print("Install httpx: pip install httpx", file=sys.stderr)
    sys.exit(1)

METRICS_FILE = Path(__file__).parent / "metrics.json"
BASE_URL = os.getenv("CARTESIA_API_BASE", "https://api.cartesia.ai")
API_VERSION = "2026-03-01"


def create_metric(client: httpx.Client, name: str, prompt: str) -> dict:
    response = client.post(
        "/agents/metrics",
        json={"name": name, "prompt": prompt},
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Failed to create metric '{name}': {response.status_code} {response.text}")
    return response.json()


def attach_metric_to_agent(client: httpx.Client, agent_id: str, metric_id: str) -> None:
    response = client.post(f"/agents/{agent_id}/metrics/{metric_id}")
    if response.status_code >= 400:
        raise RuntimeError(
            f"Failed to attach metric {metric_id} to agent {agent_id}: "
            f"{response.status_code} {response.text}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Create Cartesia eval metrics for FreshMart agent")
    parser.add_argument("--agent-id", help="Attach created metrics to this agent ID")
    args = parser.parse_args()

    api_key = os.getenv("CARTESIA_API_KEY")
    if not api_key:
        print("Set CARTESIA_API_KEY to use the Cartesia metrics API.", file=sys.stderr)
        return 1

    definitions = json.loads(METRICS_FILE.read_text(encoding="utf-8"))
    headers = {
        "X-API-Key": api_key,
        "Cartesia-Version": API_VERSION,
        "Content-Type": "application/json",
    }

    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=30.0) as client:
        for metric in definitions:
            created = create_metric(client, metric["name"], metric["prompt"])
            metric_id = created.get("id") or created.get("metric_id")
            print(f"Created metric: {metric['name']} ({metric_id})")
            if args.agent_id and metric_id:
                attach_metric_to_agent(client, args.agent_id, metric_id)
                print(f"  Attached to agent {args.agent_id}")

    print("\nDone. Metrics will run on future calls once attached to your agent.")
    print("View results in the Cartesia Playground or via the List Metric Results API.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
