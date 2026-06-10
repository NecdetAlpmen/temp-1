"""Shared utilities for the grocery order agent."""

from __future__ import annotations

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CRM_PATH = DATA_DIR / "crm.csv"
ITEMS_PATH = DATA_DIR / "items.csv"


def normalize_phone(phone: str) -> str:
    """Normalize a phone number to digits only (keeps country code if present)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return f"1{digits}"
    return digits


def format_phone_e164(phone: str) -> str:
    """Format normalized digits as E.164 (+1...)."""
    digits = normalize_phone(phone)
    if not digits:
        return phone
    return f"+{digits}"
