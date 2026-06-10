"""CRM lookup from CSV (RAG-style customer database)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from typing import Dict, List, Optional

from grocery_agent.core.utils import CRM_PATH, format_phone_e164, normalize_phone


@dataclass(frozen=True)
class Customer:
    phone: str
    name: str
    address: str
    payment_method: str


class CRMStore:
    """Loads and queries customer records from a CSV file."""

    def __init__(self, csv_path=CRM_PATH):
        self._by_phone: Dict[str, Customer] = {}
        self._load(csv_path)

    def _load(self, csv_path) -> None:
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                phone = format_phone_e164(row["phone"])
                self._by_phone[normalize_phone(phone)] = Customer(
                    phone=phone,
                    name=row["name"].strip(),
                    address=row["address"].strip(),
                    payment_method=row["payment_method"].strip(),
                )

    def lookup(self, phone: str) -> Optional[Customer]:
        return self._by_phone.get(normalize_phone(phone))

    @staticmethod
    def _normalize_name(name: str) -> str:
        return " ".join((name or "").lower().split())

    def _names_match(self, provided: str, expected: str) -> bool:
        p = self._normalize_name(provided)
        e = self._normalize_name(expected)
        if not p or not e:
            return False
        if p == e:
            return True
        p_parts = p.split()
        e_parts = e.split()
        if len(p_parts) == 1 and p_parts[0] == e_parts[0]:
            return True
        return all(any(part == word or part.startswith(word) for part in e_parts) for word in p_parts)

    def verify(self, name: str, phone: str) -> Optional[Customer]:
        """Match a verbally provided name and phone against CRM records."""
        customer = self.lookup(phone)
        if customer is None:
            return None
        if not self._names_match(name, customer.name):
            return None
        return customer

    def all_customers(self) -> List[Customer]:
        return list(self._by_phone.values())
