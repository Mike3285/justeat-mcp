"""Replay sanitized contracts captured from the live browser and adapter."""
import asyncio
import base64
import json
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from justeat_mcp.adapters.justeat_it.auth_manager import session_identity
from justeat_mcp.adapters.justeat_it.basket_api import BasketAPI, RemoteBasket, location

FIXTURE = Path(__file__).with_name("fixtures") / "basket_live_2026_12_02.json"


def test_remote_get_update_remove_match_live_contract(monkeypatch):
    calls = json.loads(FIXTURE.read_text())["adapter_calls"]
    claims = {"iss": "fixture", "sub": "test-user", "exp": int(time.time()) + 3600}
    encoded = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    cookies = {"je-at": f"x.{encoded}.x", "je-auser": "test-anonymous",
               "activeAddress": quote(json.dumps({"address": {"location": {"lat": 45.0, "lng": 13.0}}}))}
    monkeypatch.setattr("justeat_mcp.adapters.justeat_it.basket_api.read_cookies", lambda: cookies)
    monkeypatch.setattr("justeat_mcp.adapters.justeat_it.basket_api.timestamp", lambda: "2026-12-01T23:45:00.000Z")
    observed = []

    def handle(request):
        expected = calls[len(observed)]
        assert request.method == expected["method"]
        assert str(request.url) == "https://i18n.api.just-eat.io" + expected["path"]
        assert (json.loads(request.content) if request.content else None) == expected["request"]
        assert request.headers["authorization"] == "Bearer " + cookies["je-at"]
        assert "cookie" not in request.headers
        observed.append(request)
        return httpx.Response(expected["status"], json=expected["response"])

    async def run():
        remote = RemoteBasket(BasketAPI(httpx.MockTransport(handle)))
        # The live run attached the adapter to a basket created in the browser.
        remote.data = calls[0]["response"]
        remote.geo = location(cookies)
        remote.session = session_identity(cookies)
        results = [await remote.refresh(), await remote.set_quantity("line-live-1", 2),
                   await remote.refresh(), await remote.set_quantity("line-live-1", 1),
                   await remote.refresh(), await remote.remove("line-live-1"), await remote.refresh()]
        assert [[p["quantity"] for p in r["items"]] for r in results] == [[1], [2], [2], [1], [1], [], []]
        assert [r["totals_eur"]["SubTotal"] for r in results] == [5.5, 11, 11, 5.5, 5.5, 0, 0]
        assert all(r["synced_with_justeat"] and not r["write_outcome_unknown"] for r in results)

    asyncio.run(run())
    assert len(observed) == len(calls) == 7


def test_live_browser_and_adapter_write_contracts_agree():
    fixture = json.loads(FIXTURE.read_text())
    adapter_writes = [call for call in fixture["adapter_calls"] if call["method"] == "PUT"]
    for browser, adapter in zip(fixture["browser_writes"], adapter_writes, strict=True):
        assert browser["status"] == adapter["status"] == 200
        assert browser["request"]["product"] == adapter["request"]["product"]
        assert browser["response"]["BasketSummary"]["Products"] == adapter["response"]["BasketSummary"]["Products"]
    # Native removal includes location; the adapter's smaller payload also passed live.
    assert "orderDetails" in fixture["browser_writes"][-1]["request"]
    assert "orderDetails" not in adapter_writes[-1]["request"]
