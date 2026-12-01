"""FastMCP tools for Just Eat Italy. Read-only remote access, local draft ordering."""
from __future__ import annotations

import os

from fastmcp import FastMCP

from .auth import auth_report
from .cart import DraftCart
from .catalog import extract_menu, extract_restaurants
from .client import AREA_URL, JustEatClient, ensure_allowed_url

mcp = FastMCP("Just Eat Italia — local prototype")
site = JustEatClient()
cart = DraftCart()


@mcp.tool
def connection_status() -> dict:
    """Report available cookie NAMES only, TRAWL configuration, and authentication limitations."""
    return {"site": AREA_URL, **auth_report(), "trawl_configured": bool(os.getenv("TRAWL_URL"))}


@mcp.tool
async def search_restaurants(query: str = "", limit: int = 20) -> dict:
    """Discover restaurants from the public 34125 Trieste area listing, optionally filtering by name."""
    html = await site.get_html(AREA_URL)
    items = extract_restaurants(html, search=query, limit=limit)
    return {
        "restaurants": items, "count": len(items), "source": AREA_URL,
        "extraction_status": "best_effort" if items else "needs_live_dom_or_api_mapping",
        "note": "Availability and delivery address are not verified.",
    }


@mcp.tool
async def restaurant_menu(restaurant_url: str, limit: int = 200) -> dict:
    """Attempt to discover menu items from public structured JSON. No invented menu prices."""
    ensure_allowed_url(restaurant_url)
    if "/restaurants-" not in restaurant_url or "/menu" not in restaurant_url:
        raise ValueError("Expected a Just Eat restaurant /menu URL")
    html = await site.get_html(restaurant_url)
    products = extract_menu(html, restaurant_url, limit=limit)
    cart.remember_products(restaurant_url, products)
    return {
        "restaurant_url": restaurant_url, "products": products, "count": len(products),
        "extraction_status": "best_effort" if products else "needs_live_dom_or_api_mapping",
        "note": "Products may require modifiers that the prototype cannot configure.",
    }


@mcp.tool
async def search_menu(restaurant_url: str, query: str, limit: int = 30) -> dict:
    """Search an individual restaurant's discoverable menu items by name/description."""
    menu = await restaurant_menu(restaurant_url, limit=500)
    q = query.casefold().strip()
    results = [p for p in menu["products"] if q in p["name"].casefold() or q in p["description"].casefold()]
    return {"restaurant_url": restaurant_url, "products": results[:max(1, min(limit, 100))],
            "count": len(results), "extraction_status": menu["extraction_status"]}


@mcp.tool
def select_restaurant(restaurant_url: str) -> dict:
    """Choose restaurant for an in-memory draft cart (clears any previous draft)."""
    ensure_allowed_url(restaurant_url)
    if "/restaurants-" not in restaurant_url or "/menu" not in restaurant_url:
        raise ValueError("Expected a Just Eat restaurant /menu URL")
    return cart.select_restaurant(restaurant_url)


@mcp.tool
def add_to_draft_cart(product_id: str, quantity: int = 1) -> dict:
    """Add a discovered item to a LOCAL DRAFT ONLY; nothing is sent to Just Eat."""
    return cart.add(product_id, quantity)


@mcp.tool
def remove_from_draft_cart(product_id: str) -> dict:
    """Remove an item from the local draft cart."""
    return cart.remove(product_id)


@mcp.tool
def view_draft_cart() -> dict:
    """Review draft with estimated subtotal; delivery, promotions and modifiers excluded."""
    return cart.review()


@mcp.tool
def clear_draft_cart() -> dict:
    """Clear the local draft cart without affecting the real Just Eat website."""
    return cart.clear()


@mcp.tool
def checkout_handoff() -> dict:
    """Return manual handoff information. DOES NOT submit order or authorize payment."""
    review = cart.review()
    return {
        **review,
        "action": "manual_browser_handoff_required",
        "open_url": review["restaurant_url"],
        "instructions": "Open restaurant in your logged-in browser, configure products/variants, add to REAL Just Eat basket, verify address/fees/total and personally confirm and pay.",
        "warning": "Draft items are NOT in the real Just Eat basket. This tool performs no payment or purchase.",
    }


def main():
    mcp.run()


if __name__ == "__main__":
    main()
