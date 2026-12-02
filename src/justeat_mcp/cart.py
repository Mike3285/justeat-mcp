"""Provider-independent in-memory draft with injectable option validation."""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from threading import RLock


class DraftCart:
    def __init__(self, *, validate_modifiers: Callable[[dict, list[dict] | None], list[dict]],
                 line_subtotal: Callable[[dict], Decimal], sync_field: str = "synced_with_provider"):
        self.validate_modifiers = validate_modifiers
        self.sync_field = sync_field
        self.line_subtotal = line_subtotal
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

    def add(self, product_id: str, quantity: int, modifiers: list[dict] | None = None) -> dict:
        if not 1 <= quantity <= 20:
            raise ValueError("Quantity must be between 1 and 20")
        with self._lock:
            product = self.products.get(product_id)
            if not product:
                raise ValueError("Unknown product: call restaurant_menu before adding")
            options = product.get("options")
            if options is None and product.get("options_may_be_required"):
                raise ValueError("Product options are unavailable; reload the menu")
            groups = self.validate_modifiers(options, modifiers) if options else []
            current = self.lines.get(product_id, {"product": product, "quantity": 0, "modifiers": groups})
            if current["modifiers"] != groups:
                raise ValueError("Remove the existing draft line before changing modifiers")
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
            subtotal = sum((self.line_subtotal(line) for line in self.lines.values()), Decimal("0.00"))
            return {
                "mode": "local_draft_only",
                self.sync_field: False,
                "restaurant_url": self.restaurant_url,
                "lines": [{"product": x["product"], "quantity": x["quantity"], "modifiers": x["modifiers"]} for x in self.lines.values()],
                "estimated_subtotal_eur": str(subtotal.quantize(Decimal("0.01"))),
                "delivery_fees_and_promotions_included": False,
                "checkout_enabled": False,
            }

    def clear(self) -> dict:
        with self._lock:
            self.lines = {}
            return self.review()
