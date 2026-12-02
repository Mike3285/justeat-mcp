"""Check shared components with provider-independent inputs and policies."""
import asyncio
from decimal import Decimal

import httpx
import pytest

from justeat_mcp.cart import DraftCart
from justeat_mcp.client import SiteClient
from justeat_mcp.text import matches


def test_draft_accepts_independent_modifier_and_pricing_schema():
    def validate(options, selections):
        assert options == {'extras': ['cheese']}
        return [{'extra': item['extra']} for item in selections]

    cart = DraftCart(validate_modifiers=validate,
                     line_subtotal=lambda line: Decimal('4.25') * line['quantity'])
    cart.remember_products('https://food.example/menu', [
        {'id': 'sandwich', 'options': {'extras': ['cheese']}}])
    result = cart.add('sandwich', 2, [{'extra': 'cheese'}])
    assert result['estimated_subtotal_eur'] == '8.50'
    assert result['synced_with_provider'] is False
    assert result['lines'][0]['modifiers'] == [{'extra': 'cheese'}]


def test_http_redirects_use_injected_site_policy(monkeypatch):
    seen = []

    def validate(url):
        if not url.startswith('https://food.example/'):
            raise ValueError('Foreign origin')
        return url

    def respond(request):
        seen.append(request)
        return httpx.Response(302, headers={'location': 'https://other.example/menu'})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: real_client(
        transport=httpx.MockTransport(respond), **kwargs))
    client = SiteClient(validate_url=validate, cookie_reader=lambda: {'session': 'private'})
    with pytest.raises(ValueError, match='Foreign origin'):
        asyncio.run(client._direct_get('https://food.example/menu', public=False))
    assert len(seen) == 1
    assert seen[0].headers['cookie'] == 'session=private'


def test_text_search_is_provider_independent():
    assert matches('cafe piz', 'Café', 'Pizzeria')
    assert not matches('burger', 'Pizzeria')
