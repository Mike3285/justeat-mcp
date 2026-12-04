"""FastMCP tools for Just Eat Italy. Public catalog, local drafts and restricted remote basket ordering (no payment)."""
from __future__ import annotations

import os
import time
import asyncio
import re
import unicodedata
from typing import Literal
from .next_catalog import state_from_html, restaurant_rows, filter_restaurants, menu_data, matches

from fastmcp import FastMCP

from .menu_cdn import load_full_menu, product_options
from .auth import auth_report
from .cart import DraftCart
from .basket_api import RemoteBasket
from .catalog import extract_menu, extract_restaurants
from .client import JustEatClient, ensure_allowed_url

INSTRUCTIONS = (
    "Before searching for restaurants or cuisines, ask the user for their five-digit Italian "
    "postal code (CAP) and city if either is missing. Pass both as separate arguments. "
    "Use location details the user has already provided and never guess a missing value."
)
site = JustEatClient()
cart = DraftCart()
remote = RemoteBasket()


def connection_status() -> dict:
    """Report available cookie NAMES only, TRAWL configuration, and authentication limitations."""
    return {"site": "https://www.justeat.it/", **auth_report(), "trawl_configured": bool(os.getenv("TRAWL_URL"))}


_catalog_cache = {}
_catalog_lock = asyncio.Lock()


def _area_url(postal_code: str, city: str) -> str:
    postal_code = postal_code.strip()
    if not re.fullmatch(r"[0-9]{5}", postal_code):
        raise ValueError("Ask the user for a five-digit Italian postal code (CAP)")
    normalized = unicodedata.normalize("NFKD", city.strip().lower())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    if not re.fullmatch(r"[a-z]+(?:[\s.'’\-]+[a-z]+)*", normalized):
        raise ValueError("Ask the user for the name of their city")
    slug = re.sub(r"[^a-z]+", "-", normalized)
    return f"https://www.justeat.it/area/{postal_code}-{slug}"


async def _area_rows(postal_code: str, city: str):
    url = _area_url(postal_code, city)
    async with _catalog_lock:
        cached = _catalog_cache.get(url)
        if cached and time.monotonic() - cached[0] < 60:
            return url, cached[1]
        state = state_from_html(await site.get_html(url, public=True))
        if state is None:
            raise ValueError("Just Eat catalog state missing")
        rows = restaurant_rows(state)
        _catalog_cache[url] = (time.monotonic(), rows)
        return url, rows


async def search_restaurants(postal_code: str, city: str, query: str = "", limit: int = 20, cuisine: str | None = None,
    min_rating: float | None = None, open_now: bool = False,
    max_delivery_minutes: int | None = None, max_minimum_order: float | None = None,
    max_delivery_fee: float | None = None, free_delivery: bool = False,
    sort_by: Literal["relevance", "rating", "delivery_time", "delivery_fee", "distance", "minimum_order"] = "relevance") -> dict:
    """Search by name or cuisine. Ask the user for any missing CAP or city before calling.

    Pass postal_code as a five-digit string and city as the city name. Delivery fee
    filters use the fee at minimum order; ETA filters use the upper bound.
    Availability describes the area rather than a specific delivery address.
    """
    url, rows = await _area_rows(postal_code, city)
    found = filter_restaurants(rows, query, cuisine, min_rating, open_now, max_delivery_minutes, max_minimum_order, max_delivery_fee, free_delivery, sort_by)
    items = found[:max(1, min(limit, 500))]
    return {"restaurants": items, "count": len(items), "total_matches": len(found), "catalog_count": len(rows), "source": url, "extraction_status": "next_data", "note": "Public area snapshot, cached up to 60 seconds; exact delivery address and checkout fees not verified."}


async def list_cuisines(postal_code: str, city: str) -> dict:
    """List cuisines. Ask the user for any missing CAP or city before calling.

    Pass postal_code as a five-digit string and city as the city name.
    """
    from collections import Counter
    url, rows = await _area_rows(postal_code, city)
    return {"source": url, "cuisines": dict(Counter(c for r in rows for c in set(r["cuisines"])).most_common())}


_menu_cache = {}
_menu_lock = asyncio.Lock()


async def _load_menu(restaurant_url: str) -> dict:
    ensure_allowed_url(restaurant_url)
    if "/restaurants-" not in restaurant_url or "/menu" not in restaurant_url:
        raise ValueError("Expected a Just Eat restaurant /menu URL")
    async with _menu_lock:
        cached = _menu_cache.get(restaurant_url)
        if cached and time.monotonic() - cached[0] < 60:
            return cached[1].copy()
        state = state_from_html(await site.get_html(restaurant_url, public=True))
        if state is None: raise ValueError("Just Eat menu state missing")
        menu = await load_full_menu(state)
        _menu_cache[restaurant_url] = (time.monotonic(), menu)
        if len(_menu_cache) > 32:
            _menu_cache.pop(next(iter(_menu_cache)))
        return menu.copy()


def _menu_summary(menu):
    return {k: v for k, v in menu.items() if k not in ('modifier_groups', 'modifier_sets', 'deal_groups', 'quantity_restrictions', 'menu_groups')}


async def get_product_options(restaurant_url: str, variation_id: str) -> dict:
    """Resolve public modifier groups for an exact variation ID; live availability is not verified."""
    return product_options(await _load_menu(restaurant_url), variation_id)


async def restaurant_menu(restaurant_url: str, limit: int = 200) -> dict:
    """Read full public CDN menu variants. Active schedule and stock are not verified."""
    menu = await _load_menu(restaurant_url)
    products = menu.pop("products")
    # Reading another menu must not erase the existing draft.
    if cart.restaurant_url is None or cart.restaurant_url == restaurant_url:
        cart.remember_products(restaurant_url, [dict(p, options=product_options({**menu, "products": products}, p["variation_id"])) for p in products])
    items = [dict(p, options=product_options({**menu, "products": products}, p["variation_id"])) for p in products[:max(1, min(limit, 500))]]
    return {**_menu_summary(menu), "restaurant_url": restaurant_url, "products": items, "count": len(items), "total_variants": len(products), "extraction_status": "cdn_complete" if menu["cdn_complete"] else "partial", "note": "Use get_product_options for modifiers. Active schedule and availability not verified."}


async def search_menu(restaurant_url: str, query: str, limit: int = 30) -> dict:
    """Search full public CDN variants by name, description or category."""
    menu = await _load_menu(restaurant_url)
    products = menu.pop("products")
    if cart.restaurant_url is None or cart.restaurant_url == restaurant_url:
        cart.remember_products(restaurant_url, [dict(p, options=product_options({**menu, "products": products}, p["variation_id"])) for p in products])
    found = [p for p in products if matches(query, p["name"], p["description"], *p["categories"])]
    items = [dict(p, options=product_options({**menu, "products": products}, p["variation_id"])) for p in found[:max(1, min(limit, 500))]]
    return {**_menu_summary(menu), "restaurant_url": restaurant_url, "products": items, "count": len(items), "total_matches": len(found), "extraction_status": "cdn_complete" if menu["cdn_complete"] else "partial"}


def select_restaurant(restaurant_url: str) -> dict:
    """Choose restaurant for an in-memory draft cart (clears any previous draft)."""
    ensure_allowed_url(restaurant_url)
    if "/restaurants-" not in restaurant_url or "/menu" not in restaurant_url:
        raise ValueError("Expected a Just Eat restaurant /menu URL")
    return cart.select_restaurant(restaurant_url)


def add_to_draft_cart(product_id: str, quantity: int = 1, modifiers: list[dict] | None = None) -> dict:
    """Add a discovered item to a LOCAL DRAFT ONLY; nothing is sent to Just Eat."""
    return cart.add(product_id, quantity, modifiers)


def remove_from_draft_cart(product_id: str) -> dict:
    """Remove an item from the local draft cart."""
    return cart.remove(product_id)


def view_draft_cart() -> dict:
    """Review draft with estimated subtotal; delivery and promotions excluded."""
    return cart.review()


def clear_draft_cart() -> dict:
    """Clear the local draft cart without affecting the real Just Eat website."""
    return cart.clear()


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


async def verify_auth() -> dict:
    """Check authentication against the observed account endpoint; do not return profile data."""
    return await remote.api.verify_auth()


async def get_delivery_menu_groups(restaurant_url: str) -> dict:
    """List menu groups and schedules for delivery; used to resolve active menu IDs."""
    menu = await _load_menu(restaurant_url)
    return {"restaurant_id": menu["restaurant_id"], "menu_groups": [g for g in menu["menu_groups"] if "delivery" in g.get("serviceTypes", [])]}


async def add_to_cart(restaurant_url: str, variation_id: str, quantity: int = 1,
                      modifiers: list[dict] | None = None, customer_notes: str = "",
                      menu_group_id: str | None = None,
                      delivery_coordinates: tuple[float, float] | None = None) -> dict:
    """Add to a real Just Eat basket as a guest or with a configured login.

    For a new delivery basket, pass the verified delivery (latitude, longitude)
    if the cookie file has no activeAddress. Do not guess the user's location.
    Each modifier needs group_id, modifier_id and quantity. This tool prepares a basket.
    """
    menu = await _load_menu(restaurant_url)
    return await remote.add(restaurant_url, menu, variation_id, quantity, modifiers, customer_notes,
                            menu_group_id, delivery_coordinates)


async def get_cart(refresh: bool = True) -> dict:
    """Read the remote basket. Set refresh=false for the last successful response snapshot."""
    if refresh:
        return await remote.refresh()
    async with remote.lock:
        return remote.view()


async def update_cart_item(basket_product_id: str, quantity: int) -> dict:
    """Change quantity on a single unambiguous basket line."""
    return await remote.set_quantity(basket_product_id, quantity)


async def remove_cart_item(basket_product_id: str) -> dict:
    """Remove a single unambiguous basket line."""
    return await remote.remove(basket_product_id)


async def prepare_checkout() -> dict:
    """Freeze remote basket writes and open a dedicated browser for human review. Never confirms or pays an order."""
    from .browser_handoff import open_browser
    result = await remote.handoff()
    browser = await open_browser(result)
    result.update(browser)
    if browser.get('browser_checkout_verified'):
        result.update(status='awaiting_user_confirmation', browser_basket_link_verified=True,
                      warning='Review contents, address and final charges in the browser; only you may confirm and pay.')
    elif result['guest_session']:
        result['status'] = 'manual_browser_review_required'
        if browser.get('browser_basket_link_verified'):
            result['warning'] = 'Review the basket and enter any missing delivery details in the browser to proceed as a guest.'
        else:
            result['warning'] = 'The guest basket exists, but the browser could not verify it. Use the same guest session when opening Just Eat.'
    else:
        result.update(status='manual_browser_review_required',
                      warning='Checkout was not verified. Review the opened menu or sign in manually; the standalone checkout URL may not restore the basket.')
    return result


def register_tools(mcp: FastMCP) -> None:
    """Register the Just Eat tools without owning the server lifecycle."""
    for tool in (
        connection_status,
        search_restaurants,
        list_cuisines,
        get_product_options,
        restaurant_menu,
        search_menu,
        select_restaurant,
        add_to_draft_cart,
        remove_from_draft_cart,
        view_draft_cart,
        clear_draft_cart,
        checkout_handoff,
        verify_auth,
        get_delivery_menu_groups,
        add_to_cart,
        get_cart,
        update_cart_item,
        remove_cart_item,
        prepare_checkout,
    ):
        mcp.tool(tool)
