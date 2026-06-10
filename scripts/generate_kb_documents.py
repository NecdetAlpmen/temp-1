#!/usr/bin/env python3
"""Generate knowledge-base document payloads from CSV data."""

from __future__ import annotations

import csv
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUT_DIR = PROJECT_ROOT / "knowledge_base" / "generated"


def crm_documents() -> list[dict]:
    docs = []
    with open(DATA_DIR / "crm.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            phone = row["phone"].strip()
            content = (
                f"Customer record\n"
                f"Phone: {phone}\n"
                f"Name: {row['name'].strip()}\n"
                f"Address: {row['address'].strip()}\n"
                f"Payment method: {row['payment_method'].strip()}\n"
                f"Use this record when the caller's phone number matches {phone}."
            )
            docs.append(
                {
                    "name": f"CRM — {row['name'].strip()} ({phone})",
                    "content": content,
                    "metadata": {"source": "crm", "phone": phone, "category": "customer"},
                }
            )
    return docs


def catalog_document() -> dict:
    lines = ["FreshMart Product Catalog", ""]
    with open(DATA_DIR / "items.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stock = "in stock" if row["in_stock"].strip().lower() == "true" else "out of stock"
            lines.append(
                f"- {row['name'].strip()} | SKU {row['sku']} | "
                f"{row['category'].strip()} | ${float(row['price']):.2f} per {row['unit'].strip()} | {stock}"
            )
    return {
        "name": "FreshMart Product Catalog",
        "content": "\n".join(lines),
        "metadata": {"source": "catalog", "category": "products"},
    }


def static_documents() -> list[dict]:
    docs = []
    doc_dir = PROJECT_ROOT / "knowledge_base" / "documents"
    for path in sorted(doc_dir.glob("*.md")):
        docs.append(
            {
                "name": path.stem.replace("_", " ").title(),
                "content": path.read_text(encoding="utf-8"),
                "metadata": {"source": "policy", "category": "policy"},
            }
        )
    return docs


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_docs = crm_documents() + [catalog_document()] + static_documents()
    manifest = {"documents": all_docs}
    out_path = OUT_DIR / "manifest.json"
    out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(all_docs)} documents to {out_path}")


if __name__ == "__main__":
    main()
