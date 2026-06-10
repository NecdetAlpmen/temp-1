#!/usr/bin/env python3
"""
Upload FreshMart knowledge-base documents to Cartesia and attach the folder to your agent.

Prerequisites:
  - CARTESIA_API_KEY in project root .env (or environment)
  - Run `python scripts/generate_kb_documents.py` first

Usage:
  python scripts/upload_knowledge_base.py
  python scripts/upload_knowledge_base.py --agent-id agent_abc123
  python scripts/upload_knowledge_base.py --folder-id folder_existing
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

try:
    import httpx
except ImportError:
    print("Install httpx: pip install httpx", file=sys.stderr)
    sys.exit(1)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = PROJECT_ROOT / "knowledge_base" / "generated" / "manifest.json"
BASE_URL = os.getenv("CARTESIA_API_BASE", "https://api.cartesia.ai")
API_VERSION = "2026-03-01"


def api_client() -> httpx.Client:
    api_key = os.getenv("CARTESIA_API_KEY")
    if not api_key:
        raise SystemExit("Set CARTESIA_API_KEY")
    return httpx.Client(
        base_url=BASE_URL,
        headers={
            "X-API-Key": api_key,
            "Cartesia-Version": API_VERSION,
            "Content-Type": "application/json",
        },
        timeout=60.0,
    )


def create_folder(client: httpx.Client, name: str) -> str:
    resp = client.post("/agents/folders", json={"name": name, "parent_id": None})
    resp.raise_for_status()
    folder_id = resp.json()["id"]
    print(f"Created folder: {folder_id} ({name})")
    return folder_id


def upload_document(client: httpx.Client, folder_id: str, doc: dict) -> None:
    resp = client.post(
        "/agents/documents",
        json={
            "folder_id": folder_id,
            "name": doc["name"],
            "content": doc["content"],
            "metadata": doc.get("metadata", {}),
        },
    )
    resp.raise_for_status()
    print(f"  Uploaded: {doc['name']}")


def attach_folder_to_agent(client: httpx.Client, folder_id: str, agent_id: str) -> None:
    resp = client.patch(
        f"/agents/folders/{folder_id}",
        json={"agents": [{"id": agent_id}]},
    )
    resp.raise_for_status()
    print(f"Attached folder {folder_id} to agent {agent_id}")


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")

    parser = argparse.ArgumentParser(description="Upload FreshMart KB to Cartesia")
    parser.add_argument("--agent-id", help="Attach folder to this Cartesia agent ID")
    parser.add_argument("--folder-id", help="Upload into an existing folder instead of creating one")
    parser.add_argument("--folder-name", default="FreshMart Grocery KB")
    args = parser.parse_args()

    if not MANIFEST.exists():
        print("Run: python scripts/generate_kb_documents.py", file=sys.stderr)
        return 1

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    documents = manifest["documents"]

    with api_client() as client:
        folder_id = args.folder_id or create_folder(client, args.folder_name)
        for doc in documents:
            upload_document(client, folder_id, doc)
        if args.agent_id:
            attach_folder_to_agent(client, folder_id, args.agent_id)

    print("\nKnowledge base ready.")
    print("Test via Playground call/chat or: cartesia call +1XXXXXXXXXX")
    if not args.agent_id:
        print("Tip: re-run with --agent-id to attach folder to your deployed agent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
