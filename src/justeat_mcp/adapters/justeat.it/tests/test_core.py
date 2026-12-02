import pytest
from justeat_mcp.adapters.justeat_it.auth import load_cookie_json, read_cookies, auth_report
from justeat_mcp.adapters.justeat_it.client import ensure_allowed_url
from justeat_mcp.adapters.justeat_it.catalog import extract_restaurants, extract_menu
from justeat_mcp.adapters.justeat_it.cart import DraftCart


def test_json_cookie_loading(tmp_path, monkeypatch):
    import json
    path = tmp_path / "cookies.json"
    example = {"je-at": "mock.jwt.value", "je-rt": "dummy-refresh", "activeAddress": "%7B%7D"}
    path.write_text(json.dumps(example), encoding="utf-8")
    path.chmod(0o600)
    monkeypatch.setenv("JE_COOKIE_FILE", str(path))
    assert load_cookie_json(path) == example
    assert read_cookies() == example
    report = auth_report()
    assert report["cookie_format"] == "json"
    assert "je-at" in report["documented_login_cookies_present"]
    assert "mock.jwt.value" not in str(report)
    assert report["login_verified"] is False


def test_reject_insecure_or_malformed_cookie_json(tmp_path):
    path = tmp_path / "cookies.json"
    path.write_text('{"je-at": 123}', encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ValueError):
        load_cookie_json(path)
    path.write_text('{"je-at": "value\\r\\nInjected: yes"}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_cookie_json(path)
    path.write_text('{"je-at": "dummy"}', encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(PermissionError):
        load_cookie_json(path)


def test_reject_non_object_cookie_json(tmp_path):
    path = tmp_path / "cookies.json"
    path.write_text('["not a dictionary"]', encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ValueError):
        load_cookie_json(path)


def test_restrict_hosts():
    assert ensure_allowed_url("https://www.justeat.it/area/34125-trieste")
    with pytest.raises(ValueError):
        ensure_allowed_url("http://www.justeat.it/area/34125-trieste")
    with pytest.raises(ValueError):
        ensure_allowed_url("https://www.justeat.it.attacker.invalid/a")
    with pytest.raises(ValueError):
        ensure_allowed_url("https://user:pass@www.justeat.it/a")


def test_extract_restaurant_links():
    html = '''<a href="/restaurants-soy-restaurant-trieste/menu"><h3>Soy Restaurant</h3></a>
    <a href="/restaurants-assaje1-trieste/menu"><h3>Assaje</h3></a>'''
    assert len(extract_restaurants(html)) == 2
    assert extract_restaurants(html, "soy")[0]["name"] == "Soy Restaurant"


def test_menu_from_explicit_product_json():
    html = '''<script type="application/ld+json">{"@type":"Product","name":"Margherita",
        "offers":{"price":"8.50","priceCurrency":"EUR"}}</script>'''
    products = extract_menu(html, "https://www.justeat.it/restaurants-test/menu")
    assert products[0]["price_eur"] == "8.50"


def test_draft_cart():
    cart = DraftCart()
    url = "https://www.justeat.it/restaurants-test/menu"
    cart.select_restaurant(url)
    cart.remember_products(url, [{"id": "p1", "name": "Margherita", "price_eur": "8.50", "options_may_be_required": False}])
    result = cart.add("p1", 2)
    assert result["estimated_subtotal_eur"] == "17.00"
    assert result["synced_with_justeat"] is False
    assert not result["checkout_enabled"]
    assert cart.remove("p1")["estimated_subtotal_eur"] == "0.00"


def test_cart_refuses_unverified_modifiers():
    cart = DraftCart()
    url = "https://www.justeat.it/restaurants-test/menu"
    cart.remember_products(url, [{"id":"a", "name":"Pizza", "price_eur":"8.00", "options_may_be_required":True}])
    with pytest.raises(ValueError):
        cart.add("a", 1)


def test_json_cookie_map_is_sent_only_on_authenticated_requests(tmp_path, monkeypatch):
    import asyncio
    import json
    import httpx
    from justeat_mcp.adapters.justeat_it.client import JustEatClient

    path = tmp_path / "cookies.json"
    path.write_text(json.dumps({"je-at": "example-token", "je-rt": "example-refresh"}))
    path.chmod(0o600)
    monkeypatch.setenv("JE_COOKIE_FILE", str(path))
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("cookie", ""))
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>ok</html>")

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def fake_async_client(*args, **kwargs):
        return real_async_client(*args, transport=transport, **kwargs)

    monkeypatch.setattr("justeat_mcp.adapters.justeat_it.client.httpx.AsyncClient", fake_async_client)

    async def verify():
        client = JustEatClient()
        await client._direct_get("https://www.justeat.it/area/34125-trieste", public=True)
        await client._direct_get("https://www.justeat.it/area/34125-trieste", public=False)

    asyncio.run(verify())
    assert seen[0] == ""
    assert "je-at=example-token" in seen[1]
    assert "je-rt=example-refresh" in seen[1]


def test_draft_optional_and_required_modifiers():
    cart = DraftCart()
    options = {'missing_option_references': [], 'deal_groups': [], 'modifier_groups': [
        {'id': 'g', 'name': 'Extras', 'min_choices': 0, 'max_choices': 2, 'options': [
            {'modifier_id': 'm', 'min_choices': 0, 'max_choices': 2, 'addition_price_eur': 1.5}]}]}
    cart.remember_products('https://www.justeat.it/restaurants-x/menu', [
        {'id': 'p', 'name': 'Pizza', 'price_eur': '9.00', 'options_may_be_required': True, 'options': options}])
    result = cart.add('p', 1, [{'group_id': 'g', 'modifier_id': 'm', 'quantity': 1}])
    assert result['estimated_subtotal_eur'] == '10.50'
    cart.clear()
    assert cart.add('p', 1)['estimated_subtotal_eur'] == '9.00'
    options['modifier_groups'][0]['min_choices'] = 1
    cart.clear()
    with pytest.raises(ValueError):
        cart.add('p', 1)
