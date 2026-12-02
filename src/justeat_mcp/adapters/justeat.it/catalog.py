"""Conservative, best-effort extraction from public HTML and JSON data."""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .client import ensure_allowed_url
from .next_catalog import state_from_html, restaurant_rows, filter_restaurants, menu_data

MENU_PATH = re.compile(r"^/restaurants-[a-zA-Z0-9._%~-]+(?:/menu)?/?$")


def _embedded_json(soup: BeautifulSoup):
    for element in soup.find_all("script"):
        if element.get("type") not in ("application/ld+json", "application/json") and element.get("id") != "__NEXT_DATA__":
            continue
        if not element.string:
            continue
        try:
            yield json.loads(element.string)
        except (json.JSONDecodeError, TypeError):
            continue


def _walk(value):
    if isinstance(value, dict):
        yield value
        for x in value.values():
            yield from _walk(x)
    elif isinstance(value, list):
        for x in value:
            yield from _walk(x)


def _canonical_restaurant(url: str) -> str | None:
    url = urljoin("https://www.justeat.it", url)
    try:
        ensure_allowed_url(url)
    except ValueError:
        return None
    p = urlsplit(url)
    if not MENU_PATH.match(p.path):
        return None
    path = p.path.rstrip("/")
    if not path.endswith("/menu"):
        path += "/menu"
    return "https://www.justeat.it" + path


def extract_restaurants(html: str, search: str = "", limit: int = 20) -> list[dict]:
    state = state_from_html(html)
    if state is not None and "discovery" in state:
        return filter_restaurants(restaurant_rows(state), query=search)[:max(1, min(limit, 500))]
    soup = BeautifulSoup(html, "html.parser")
    restaurants = {}
    for a in soup.select("a[href]"):
        url = _canonical_restaurant(a.get("href", ""))
        if not url:
            continue
        parts = [a.get_text(" ", strip=True)]
        for image in a.select("img[alt]"):
            parts.append(image.get("alt", ""))
        for title in a.select("h2,h3,h4"):
            parts.insert(0, title.get_text(" ", strip=True))
        name = next((p.strip() for p in parts if p and p.strip() and len(p.strip()) <= 100), "")
        if not name or name.lower() in {"ordina", "ordina ora", "menu", "scopri di più"}:
            name = urlsplit(url).path.split("/")[1].removeprefix("restaurants-").replace("-", " ").title()
        restaurants.setdefault(url, {"name": name, "url": url})
    for root in _embedded_json(soup):
        for item in _walk(root):
            url = _canonical_restaurant(str(item.get("url") or item.get("href") or ""))
            if url and isinstance(item.get("name"), str) and item["name"].strip():
                restaurants[url] = {"name": item["name"].strip(), "url": url}
    q = search.strip().casefold()
    return [v for v in restaurants.values() if q in v["name"].casefold()][:max(1, min(limit, 100))]


def _price(value) -> Decimal | None:
    if isinstance(value, dict):
        for k in ("amount", "value", "price", "fractional"):
            if k in value:
                return _price(value[k])
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        raw = str(value).strip().replace("€", "").replace(" ", "")
        if raw.count(",") == 1 and raw.count(".") <= 1:
            raw = raw.replace(".", "").replace(",", ".")
        try:
            result = Decimal(raw)
            if Decimal("0") <= result < Decimal("1000"):
                return result.quantize(Decimal("0.01"))
        except InvalidOperation:
            return None
    return None


def _item_price(item: dict) -> Decimal | None:
    candidate = item.get("price")
    if candidate is None and isinstance(item.get("offers"), dict):
        candidate = item["offers"].get("price")
    if candidate is None and isinstance(item.get("priceSpecification"), dict):
        candidate = item["priceSpecification"].get("price")
    return _price(candidate)


def extract_menu(html: str, restaurant_url: str, limit: int = 200) -> list[dict]:
    """Extract explicit Product/MenuItem-like records from JSON-LD or Next JSON.

    The current Just Eat page may use React Flight payloads or private APIs. If so
    this intentionally returns [] rather than inventing products or prices.
    """
    state = state_from_html(html)
    if state is not None and "menu" in state:
        return menu_data(state)["products"][:max(1, min(limit, 500))]
    soup = BeautifulSoup(html, "html.parser")
    products = {}
    for root in _embedded_json(soup):
        for item in _walk(root):
            name = item.get("name")
            if not isinstance(name, str) or not 2 <= len(name.strip()) <= 150:
                continue
            price = _item_price(item)
            if price is None:
                continue
            item_type = str(item.get("@type", ""))
            looks_like_product = (
                "product" in item_type.lower()
                or "menuitem" in item_type.lower()
                or any(k in item for k in ("productId", "product_id", "modifiers", "variations", "options", "description"))
            )
            if not looks_like_product:
                continue
            raw_id = str(item.get("productId") or item.get("product_id") or item.get("id") or "")
            key = hashlib.sha256(f"{restaurant_url}|{raw_id}|{name}|{price}".encode()).hexdigest()[:16]
            products[key] = {
                "id": key, "name": name.strip(), "price_eur": str(price),
                "description": str(item.get("description") or "")[:400],
                "options_may_be_required": any(k in item for k in ("modifiers", "variations", "options")),
            }
    return list(products.values())[:max(1, min(limit, 500))]
