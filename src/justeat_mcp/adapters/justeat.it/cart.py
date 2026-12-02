"""Local draft configured for the Just Eat menu and modifier schema."""
from decimal import Decimal

from justeat_mcp.cart import DraftCart as BaseDraftCart
from .basket_api import validate_modifiers


def line_subtotal(line: dict) -> Decimal:
    product = line["product"]
    options = {(group["id"], option["modifier_id"]): option
               for group in (product.get("options") or {}).get("modifier_groups", [])
               for option in group["options"]}
    additions = sum((Decimal(str(options[group["modifierGroupId"], modifier["modifierId"]]["addition_price_eur"]))
                     * modifier["quantity"] for group in line["modifiers"] for modifier in group["modifiers"]), Decimal("0"))
    return (Decimal(product["price_eur"]) + additions) * line["quantity"]


class DraftCart(BaseDraftCart):
    def __init__(self) -> None:
        super().__init__(validate_modifiers=validate_modifiers, line_subtotal=line_subtotal,
                         sync_field="synced_with_justeat")
