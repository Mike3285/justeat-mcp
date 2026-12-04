import asyncio
import json
from datetime import datetime
from urllib.parse import quote

import httpx
import pytest
from justeat_mcp.adapters.justeat_it.basket_api import (BasketAPI, RemoteBasket, location, make_product,
                                   choose_group, summarize, ApiError)

COOKIES = {'je-at': 'mock-access', 'je-auser': 'mock-anonymous', 'je-rt': 'mock-refresh',
           'activeAddress': quote(json.dumps({'address': {'location': {'lat': 45.0, 'lng': 13.0}}}))}
MENU = {'cdn_complete': True, 'restaurant_id': '123',
        'menu_groups': [{'menuGroupId': 'g1', 'serviceTypes': ['delivery'], 'schedules': [
            {'dayOfWeek': day, 'times': [{'fromLocalTime': '00:00:00', 'toLocalTime': '23:59:59'}]}
            for day in ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']]}],
        'products': [{'id':'p1','variation_id':'p1','menu_group_ids':['g1'], 'modifier_group_ids':['m1'], 'deal_group_ids':[]}],
        'modifier_groups': {'m1': {'name':'Dough','minChoices':1,'maxChoices':1,'modifiers':['1']}},
        'modifier_sets': {'1': {'id':'x','name':'Normal','minChoices':0,'maxChoices':1}}, 'deal_groups': {}}
MODIFIERS = [{'group_id':'m1','modifier_id':'x','quantity':1}]
URL = 'https://www.justeat.it/restaurants-test/menu'


def snapshot(quantity=1, empty=False):
    return {'BasketId':'b1-v1','RestaurantId':'123','RestaurantSeoName':'test','Currency':'EUR', 'MenuGroupId':'g1', 'IsOrderable': not empty,
            'BasketSummary': {'Products': [] if empty else [{'BasketProductIds':['line1'], 'ProductId':'p1', 'Name':'Pizza', 'Quantity':quantity,
                    'UnitPrice':6, 'TotalPrice':6*quantity, 'ModifierGroups':[{'ModifierGroupId':'m1','Modifiers':[{'ModifierId':'x','Name':'Normal','Quantity':1}]}]}],
                    'BasketTotals': {'SubTotal':6*quantity,'Total':6*quantity},'Prompts':{}}}


def test_location_and_modifiers():
    assert location(COOKIES) == {'latitude':45.0,'longitude':13.0}
    for mods in [[], [{'group_id':'m1','modifier_id':'bad','quantity':1}], MODIFIERS*2]:
        with pytest.raises(ValueError): make_product(MENU,'p1',1,mods)
    payload, p = make_product(MENU,'p1',2,MODIFIERS)
    assert payload['quantity'] == 2 and payload['modifierGroups'][0]['modifiers'][0]['modifierId'] == 'x'
    assert choose_group(MENU,p,now=datetime(2026,12,1,13,0)) == 'g1'
    with pytest.raises(ValueError): choose_group(MENU,p,'bad')


def test_fixed_origin_and_no_payment():
    api = BasketAPI(httpx.MockTransport(lambda r: pytest.fail('must not send')))
    async def run():
        for method,path in [('POST','/checkout/it/b1'),('PATCH','/checkout/it/b1'),('GET','/basket/../../payment'),('POST','/payment'),('POST','/order')]:
            with pytest.raises(ValueError): await api._request(method,path,cookies=COOKIES)
    asyncio.run(run())


def test_remote_lifecycle(monkeypatch):
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.basket_api.read_cookies',lambda:COOKIES)
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.auth_manager.remaining_seconds', lambda cookies: 3600)
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.basket_api.session_identity', lambda cookies: 'mock-session')
    calls=[]
    def handler(req):
        assert req.url.host=='i18n.api.just-eat.io' and req.headers['authorization']=='Bearer mock-access'
        assert 'mock-refresh' not in str(req.headers) and 'cookie' not in req.headers
        body=json.loads(req.content) if req.content else None
        calls.append((req.method,req.url.path,body))
        if req.url.path.endswith('/options'): return httpx.Response(200,json={'currency':'EUR'})
        if req.method=='POST': return httpx.Response(200,json=snapshot())
        if req.method=='PUT':
            if 'removed' in body['product']: return httpx.Response(200,json=snapshot(empty=True))
            if 'updated' in body['product']: return httpx.Response(200,json=snapshot(1))
            return httpx.Response(200,json=snapshot(2))
        return httpx.Response(200,json=snapshot(1))
    async def run():
        r=RemoteBasket(BasketAPI(httpx.MockTransport(handler)))
        assert (await r.add(URL,MENU,'p1',1,MODIFIERS))['synced_with_justeat']
        await r.add(URL,MENU,'p1',1,MODIFIERS)
        await r.set_quantity('line1',1)
        assert (await r.refresh())['items'][0]['quantity']==1
        result=await r.handoff()
        assert result['checkout_url']=='https://www.justeat.it/checkout'
        assert not result['browser_basket_link_verified'] and not result['order_placed']
        assert (await r.handoff())['handed_off']
        with pytest.raises(ValueError): await r.remove('line1')
    asyncio.run(run())
    assert calls[0][2]['orderDetails']['location']['geoLocation']==location(COOKIES)
    assert calls[1][2]['orderDetails']['location']['geoLocation']['value']==location(COOKIES)
    assert calls[2][2]['product']['updated'][0]['quantity']=={'change':-1,'total':1}
    assert calls[-1][0:2]==('GET','/checkout/it/b1-v1/options')


@pytest.mark.parametrize("initial", [b"", b"{}", b'{"je-at":"","je-rt":"","je-auser":"","activeAddress":""}'])
def test_guest_basket_from_empty_cookie_file(tmp_path, monkeypatch, initial):
    path = tmp_path / "cookies.json"
    path.write_bytes(initial)
    path.chmod(0o600)
    monkeypatch.setenv("JE_COOKIE_FILE", str(path))
    guest = "17406db4-e3ef-49e3-8db8-31f79beec2f1"
    requests = []

    def handler(request):
        requests.append((request.method, request.url.host, request.url.path))
        assert "authorization" not in request.headers
        if request.url.host == "www.justeat.it":
            assert "x-je-auser" not in request.headers
            return httpx.Response(200, headers={"set-cookie": f"je-auser={guest}; Path=/"})
        assert request.headers["x-je-auser"] == guest
        if request.method == "POST":
            geo = json.loads(request.content)["orderDetails"]["location"]["geoLocation"]
            assert geo == {"latitude": 45.0, "longitude": 13.0}
        return httpx.Response(200, json=snapshot())

    async def run():
        basket = RemoteBasket(BasketAPI(httpx.MockTransport(handler)))
        assert (await basket.api.verify_auth())["status"] == "not_authenticated"
        await basket.add(URL, MENU, "p1", 1, MODIFIERS, delivery_coordinates=(45.0, 13.0))
        assert (await basket.api.verify_auth())["status"] == "guest"
        assert (await basket.refresh())["items"][0]["quantity"] == 1
        await basket.add(URL, MENU, "p1", 1, MODIFIERS)
        with pytest.raises(ValueError, match="Delivery location changed"):
            await basket.add(URL, MENU, "p1", 1, MODIFIERS, delivery_coordinates=(46.0, 13.0))
        result = await basket.handoff()
        assert result["guest_session"] and not result["checkout_options_reachable"]

    asyncio.run(run())
    assert json.loads(path.read_text()) == {**json.loads(initial or b"{}"), "je-auser": guest}
    assert requests == [
        ("GET", "www.justeat.it", "/restaurants-test/menu"),
        ("POST", "i18n.api.just-eat.io", "/basket"),
        ("GET", "i18n.api.just-eat.io", "/basket/b1-v1"),
        ("PUT", "i18n.api.just-eat.io", "/basket/b1-v1"),
        ("GET", "i18n.api.just-eat.io", "/basket/b1-v1"),
    ]


def test_remove_and_unknown_write(monkeypatch):
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.basket_api.read_cookies',lambda:COOKIES)
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.auth_manager.remaining_seconds', lambda cookies: 3600)
    monkeypatch.setattr('justeat_mcp.adapters.justeat_it.basket_api.session_identity', lambda cookies: 'mock-session')
    calls=[]
    def handler(req):
        calls.append(req)
        if req.method=='POST': return httpx.Response(200,json=snapshot())
        raise httpx.ReadTimeout('mock timeout',request=req)
    async def run():
        r=RemoteBasket(BasketAPI(httpx.MockTransport(handler)))
        await r.add(URL,MENU,'p1',1,MODIFIERS)
        with pytest.raises(ApiError): await r.remove('line1')
        assert r.view()['write_outcome_unknown'] and not r.view()['synced_with_justeat']
        with pytest.raises(ValueError): await r.remove('line1')
    asyncio.run(run())
    assert len(calls)==2
    assert json.loads(calls[1].content)['product']['removed'][0]['basketProductId']=='line1'
