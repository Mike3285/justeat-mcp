"""In-memory local draft cart. NEVER claims to be the real Just Eat basket."""
from __future__ import annotations

from decimal import Decimal
from threading import RLock


class DraftCart:
    def __init__(self):
        self._lock = RLock()
        self.restaurant_url: str | None = None
        self.products: dict[str, dict] = {}
        self.lines: dict[str, dict] = {}

    def select_restaurant(self, url: str) -> dict:
        with self._lock:
            self.restaurant_url = url
            self.products = {}
            self.lines = {}
            return {"restaurant_url": url, "cleared_previous_cart": True, "mode": "local_draft"}

    def remember_products(self, url: str, products: list[dict]) -> None:
        with self._lock:
            if self.restaurant_url != url:
                self.restaurant_url = url
                self.products = {}
                self.lines = {}
            self.products.update({p["id"]: p for p in products})

    def add(self, product_id: str, quantity: int) -> dict:
        if not 1 <= quantity <= 20:
            raise ValueError("Quantity must be between 1 and 20")
        with self._lock:
            product = self.products.get(product_id)
            if not product:
                raise ValueError("Unknown product: call restaurant_menu before adding")
            if product["options_may_be_required"]:
                raise ValueError("This item has possible modifiers; manual selection is required")
            current = self.lines.get(product_id, {"product": product, "quantity": 0})
            current["quantity"] += quantity
            if current["quantity"] > 20:
                raise ValueError("Maximum quantity per item is 20")
            self.lines[product_id] = current
            return self.review()

    def remove(self, product_id: str) -> dict:
        with self._lock:
            self.lines.pop(product_id, None)
            return self.review()

    def review(self) -> dict:
        with self._lock:
            subtotal = sum(
                (Decimal(x["product"]["price_eur"]) * x["quantity"] for x in self.lines.values()),
                Decimal("0.00"),
            )
            return {
                "mode": "local_draft_only",
                "synced_with_justeat": False,
                "restaurant_url": self.restaurant_url,
                "lines": [{"product": x["product"], "quantity": x["quantity"]} for x in self.lines.values()],
                "estimated_subtotal_eur": str(subtotal.quantize(Decimal("0.01"))),
                "delivery_fees_and_promotions_included": False,
                "checkout_enabled": False,
            }

    def clear(self) -> dict:
        with self._lock:
            self.lines = {}
            return self.review()
