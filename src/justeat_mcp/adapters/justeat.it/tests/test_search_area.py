import asyncio

import pytest
from fastmcp import Client

from justeat_mcp.adapters.justeat_it import server
from justeat_mcp.server import mcp


def test_search_tools_require_cap_and_city(monkeypatch):
    requests = []

    async def get_html(url, *, public):
        requests.append((url, public))
        return "catalog"

    monkeypatch.setattr(server, "_catalog_cache", {})
    monkeypatch.setattr(server.site, "get_html", get_html)
    monkeypatch.setattr(server, "state_from_html", lambda html: {})
    monkeypatch.setattr(server, "restaurant_rows", lambda state: [])

    async def run():
        async with Client(mcp) as client:
            for name in ("search_restaurants", "list_cuisines"):
                result = await client.call_tool(name, {"city": "Roma"}, raise_on_error=False)
                assert result.is_error
                result = await client.call_tool(name, {"postal_code": "00118"}, raise_on_error=False)
                assert result.is_error
            assert requests == []

            result = await client.call_tool("search_restaurants", {"postal_code": "00118", "city": "Roma"})
            assert result.structured_content["source"] == "https://www.justeat.it/area/00118-roma"
            result = await client.call_tool("list_cuisines", {"postal_code": "11020", "city": "  Quart  "})
            assert result.structured_content["source"] == "https://www.justeat.it/area/11020-quart"

    asyncio.run(run())
    assert requests == [
        ("https://www.justeat.it/area/00118-roma", True),
        ("https://www.justeat.it/area/11020-quart", True),
    ]


def test_area_url_normalizes_city_and_rejects_invalid_values():
    assert server._area_url("11100", "Aòsta  Centro") == "https://www.justeat.it/area/11100-aosta-centro"
    with pytest.raises(ValueError):
        server._area_url("118", "Roma")
    with pytest.raises(ValueError):
        server._area_url("00118", "../ Roma")
