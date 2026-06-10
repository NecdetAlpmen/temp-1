"""Grocery item catalog loaded from CSV with fuzzy search."""

from __future__ import annotations

import csv
import difflib
from dataclasses import dataclass
from typing import List, Optional

from grocery_agent.core.utils import ITEMS_PATH


@dataclass(frozen=True)
class GroceryItem:
    sku: str
    name: str
    category: str
    price: float
    unit: str
    in_stock: bool

    def describe(self) -> str:
        stock = "in stock" if self.in_stock else "out of stock"
        return f"{self.name} ({self.unit}) — ${self.price:.2f}, {stock}"


class ItemCatalog:
    """Loads and searches the grocery item list."""

    def __init__(self, csv_path=ITEMS_PATH):
        self._items: List[GroceryItem] = []
        self._by_name: dict[str, GroceryItem] = {}
        self._load(csv_path)

    def _load(self, csv_path) -> None:
        with open(csv_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                item = GroceryItem(
                    sku=row["sku"],
                    name=row["name"].strip(),
                    category=row["category"].strip(),
                    price=float(row["price"]),
                    unit=row["unit"].strip(),
                    in_stock=row["in_stock"].strip().lower() == "true",
                )
                self._items.append(item)
                self._by_name[item.name.lower()] = item

    def all_items(self) -> List[GroceryItem]:
        return list(self._items)

    def find_by_name(self, name: str) -> Optional[GroceryItem]:
        key = name.strip().lower()
        if key in self._by_name:
            return self._by_name[key]
        for item in self._items:
            if key in item.name.lower():
                return item
        matches = difflib.get_close_matches(key, self._by_name.keys(), n=1, cutoff=0.6)
        if matches:
            return self._by_name[matches[0]]
        return None

    def search(
        self,
        query: str,
        limit: int = 5,
        *,
        in_stock_only: bool = False,
        category: str | None = None,
    ) -> List[GroceryItem]:
        q = query.strip().lower()
        if not q and not category:
            pool = self._items
        else:
            pool = self._items

        scored: List[tuple[float, GroceryItem]] = []
        for item in pool:
            if in_stock_only and not item.in_stock:
                continue
            if category and item.category.lower() != category.strip().lower():
                continue
            haystack = f"{item.name} {item.category}".lower()
            if not q:
                scored.append((1.0, item))
                continue
            if q in haystack:
                scored.append((1.0, item))
                continue
            ratio = difflib.SequenceMatcher(None, q, item.name.lower()).ratio()
            if ratio >= 0.45:
                scored.append((ratio, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        seen = set()
        results: List[GroceryItem] = []
        for _, item in scored:
            if item.sku in seen:
                continue
            seen.add(item.sku)
            results.append(item)
            if len(results) >= limit:
                break
        return results

    def in_stock_in_category(self, category: str, limit: int = 5) -> List[GroceryItem]:
        return self.search("", limit=limit, in_stock_only=True, category=category)

    def list_categories(self) -> List[str]:
        return sorted({item.category for item in self._items})
