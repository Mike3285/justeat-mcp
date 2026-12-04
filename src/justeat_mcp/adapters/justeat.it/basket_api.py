"""Restricted Just Eat basket client. No order placement or payment routes."""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

import httpx

from .auth import has_login_cookies, read_cookies
from .auth_manager import fresh_cookies, guest_cookies, session_identity
from .menu_cdn import product_options

BASE = 'https://i18n.api.just-eat.io'
CHECKOUT_PAGE = 'https://www.justeat.it/checkout'
_ID = re.compile(r'[A-Za-z0-9_-]{1,160}\Z')
_FLAGS = ('enabledsmallorderfee', 'enabled-restaurant-oos', 'enabledsubstitutions',
          'enabled-auto-apply-claimed-vouchers', 'enabled-vouchers-lineitem-visibility',
          'enabled-vouchers-progressbar-visibility', 'enabled-vouchers-in-total-savings')


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def identifier(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError('Invalid native identifier')
    return value


def restaurant_slug(url):
    p = urlsplit(url)
    m = re.fullmatch(r'/restaurants-([A-Za-z0-9._~-]+)/menu/?', p.path)
    if p.scheme != 'https' or p.netloc != 'www.justeat.it' or not m or p.query or p.fragment:
        raise ValueError('Expected canonical Just Eat restaurant menu URL')
    return m.group(1)


def auth_headers(cookies, basket=False):
    if not cookies.get('je-auser'):
        raise ValueError('Just Eat session cookie je-auser is missing')
    h = {'x-je-auser': cookies['je-auser'],
         'x-jet-application': 'OneWeb', 'accept-tenant': 'it', 'Accept': 'application/json',
         'Origin': 'https://www.justeat.it', 'Referer': 'https://www.justeat.it/'}
    if cookies.get('je-at'):
        h['Authorization'] = 'Bearer ' + cookies['je-at']
    if basket:
        h.update({'x-jet-feature-' + flag: 'true' for flag in _FLAGS})
    return h


def checked_location(latitude: float, longitude: float) -> dict[str, float]:
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError('Delivery coordinates must be numbers')
    try:
        lat, lng = float(latitude), float(longitude)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Delivery coordinates must be numbers') from None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError('Delivery coordinates are outside their valid range')
    return {'latitude': lat, 'longitude': lng}


def location(cookies):
    try:
        loc = json.loads(unquote(cookies['activeAddress']))['address']['location']
        return checked_location(loc['lat'], loc['lng'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('Supply delivery_coordinates or configure a valid activeAddress cookie') from None


def checked_quantity(value):
    if type(value) is not int or not 1 <= value <= 20:
        raise ValueError('Quantity must be an integer from 1 to 20')
    return value


def choose_group(menu, product, requested=None, now=None):
    now = now or datetime.now(ZoneInfo('Europe/Rome'))
    clock = now.strftime('%H:%M:%S')
    # Only current delivery menus, no scheduled/pre-orders in this prototype.
    candidates = []
    for g in menu.get('menu_groups', []):
        gid = g.get('menuGroupId')
        if gid not in product['menu_group_ids'] or 'delivery' not in g.get('serviceTypes', []):
            continue
        for day in g.get('schedules', []):
            if day.get('dayOfWeek') != now.strftime('%A'): continue
            if any(t['fromLocalTime'] <= clock <= t['toLocalTime'] for t in day.get('times', [])):
                candidates.append(gid)
                break
    if requested is not None:
        if requested not in candidates: raise ValueError('Menu group not currently scheduled for delivery')
        return requested
    if len(candidates) != 1:
        raise ValueError('Cannot uniquely determine active delivery menu group: ' + ', '.join(candidates))
    return candidates[0]


def make_product(menu, variation_id, quantity, modifiers, customer_notes=''):
    checked_quantity(quantity)
    if not isinstance(customer_notes, str) or len(customer_notes) > 250:
        raise ValueError('Customer notes must be at most 250 characters')
    data = product_options(menu, variation_id)
    if data['missing_option_references'] or data['deal_groups']:
        raise ValueError('Incomplete options or unsupported deal groups')
    p = data['product']
    groups = validate_modifiers(data, modifiers)
    return {'date': timestamp(), 'productId': identifier(variation_id), 'quantity': quantity,
            'customerNotes': customer_notes, 'modifierGroups': groups, 'dealGroups': []}, p


def validate_modifiers(data, modifiers):
    if data['missing_option_references'] or data['deal_groups']:
        raise ValueError('Incomplete options or unsupported deal groups')
    grouped = {g['id']: {} for g in data['modifier_groups']}
    for sel in modifiers or []:
        if not isinstance(sel, dict) or set(sel) != {'group_id', 'modifier_id', 'quantity'}:
            raise ValueError('Each selection requires group_id, modifier_id, quantity')
        gid, mid, q = sel['group_id'], sel['modifier_id'], sel['quantity']
        checked_quantity(q)
        if gid not in grouped or mid in grouped[gid]: raise ValueError('Unknown group or duplicate modifier')
        grouped[gid][mid] = q
    groups = []
    for group in data['modifier_groups']:
        selected = grouped[group['id']]
        opts = {o['modifier_id']: o for o in group['options']}
        if not set(selected) <= opts.keys(): raise ValueError('Unknown modifier')
        if not group['min_choices'] <= sum(selected.values()) <= group['max_choices']:
            raise ValueError('Invalid number of selections for ' + group['name'])
        for mid, opt in opts.items():
            q = selected.get(mid, 0)
            if not (opt.get('min_choices') or 0) <= q <= (opt.get('max_choices') if opt.get('max_choices') is not None else 0):
                raise ValueError('Invalid modifier quantity')
        if selected:
            groups.append({'modifierGroupId': group['id'], 'modifiers': [{'modifierId': mid, 'quantity': q} for mid, q in selected.items()]})
    return groups


class ApiError(RuntimeError):
    pass


class BasketAPI:
    """Fixed-origin, fixed-method API. No redirects or arbitrary URL interface."""
    def __init__(self, transport=None):
        self.transport = transport

    async def cookies(self, restaurant_url: str | None = None):
        cookies = read_cookies()
        if has_login_cookies(cookies):
            return await fresh_cookies(transport=self.transport, reader=read_cookies)
        if cookies.get('je-auser') or restaurant_url is None:
            return cookies
        restaurant_slug(restaurant_url)
        return await guest_cookies(restaurant_url, transport=self.transport, reader=read_cookies)

    async def _request(self, method, path, *, payload=None, basket=False, cookies=None):
        allowed = ((method == 'POST' and path == '/basket') or
                   (method == 'PUT' and re.fullmatch(r'/basket/[A-Za-z0-9_-]{1,160}', path)) or
                   (method == 'GET' and (path == '/applications/international/consumer/me' or re.fullmatch(r'/basket/[A-Za-z0-9_-]{1,160}', path) or
                    re.fullmatch(r'/checkout/it/[A-Za-z0-9_-]{1,160}/options', path))))
        if not allowed: raise ValueError('Endpoint not allowed')
        headers = auth_headers(await self.cookies() if cookies is None else cookies, basket)
        if path.startswith('/checkout/it/'):
            headers.update({'x-jet-application-id': '16', 'x-jet-application-version': '0.1.18349'})
        async with httpx.AsyncClient(timeout=25, follow_redirects=False, trust_env=False,
                                     transport=self.transport, headers=headers) as client:
            try:
                response = await client.request(method, BASE + path, json=payload)
            except httpx.HTTPError:
                raise ApiError('Network failure; mutation outcome may be unknown. Do not retry blindly.') from None
            if response.status_code != 200:
                raise ApiError(f'Just Eat HTTP {response.status_code}; no automatic retry')
            if 'json' not in response.headers.get('content-type', '').lower():
                raise ApiError('Unexpected response content type')
            try: result = response.json()
            except ValueError: raise ApiError('Invalid response JSON') from None
            if not isinstance(result, dict): raise ApiError('Unexpected response schema')
            return result

    async def verify_auth(self):
        cookies = read_cookies()
        if not has_login_cookies(cookies):
            status = 'guest' if cookies.get('je-auser') else 'not_authenticated'
            return {'login_verified': False, 'status': status, 'account_details_returned': False}
        profile = await self._request('GET', '/applications/international/consumer/me', cookies=await self.cookies())
        if not profile.get('ConsumerStatus') or not profile.get('Email'):
            raise ApiError('Unexpected authenticated profile schema')
        return {'login_verified': True, 'status': 'authenticated', 'account_details_returned': False}

    async def create(self, payload, cookies):
        return await self._request('POST', '/basket', payload=payload, basket=True, cookies=cookies)

    async def update(self, basket_id, payload, cookies):
        return await self._request('PUT', '/basket/' + identifier(basket_id), payload=payload, basket=True, cookies=cookies)

    async def get(self, basket_id, cookies):
        return await self._request('GET', '/basket/' + identifier(basket_id), basket=True, cookies=cookies)

    async def checkout_options(self, basket_id, cookies):
        return await self._request('GET', '/checkout/it/' + identifier(basket_id) + '/options', cookies=cookies)


def summarize(data):
    summary = data['BasketSummary']
    return {'basket_id': identifier(data['BasketId']), 'restaurant_id': data['RestaurantId'],
            'restaurant_slug': data['RestaurantSeoName'], 'currency': data['Currency'],
            'menu_group_id': data['MenuGroupId'], 'orderable': data['IsOrderable'],
            'items': [{'basket_product_ids': p['BasketProductIds'], 'product_id': p['ProductId'],
                       'name': p['Name'], 'quantity': p['Quantity'], 'unit_price_eur': p['UnitPrice'],
                       'total_price_eur': p['TotalPrice'], 'discounted_price_eur': p.get('DiscountedPrice'),
                       'modifiers': [{'group_id': g['ModifierGroupId'], 'options': [
                           {'modifier_id': m['ModifierId'], 'name': m['Name'], 'quantity': m['Quantity']}
                           for m in g['Modifiers']]} for g in p.get('ModifierGroups', [])]}
                      for p in summary['Products']],
            'delivery_charge_eur': summary.get('DeliveryCharge'), 'totals_eur': summary['BasketTotals'],
            'adjustments': [{k: a.get(k) for k in ('Type','Name','Adjustment','Description')} for a in summary.get('Adjustments', [])],
            'prompts': {k: summary.get('Prompts', {}).get(k) for k in ('TopUpToMov','InvalidProducts','OfflineProducts','RefreshMenu','RequiresOther')},
            'synced_with_justeat': True, 'order_placed': False, 'payment_completed': False,
            'source': 'last_successful_basket_response'}


class RemoteBasket:
    def __init__(self, api=None):
        self.api = api or BasketAPI()
        self.lock = asyncio.Lock()
        self.data = None
        self.geo = None
        self.uses_saved_location = True
        self.session = None
        self.uncertain = False
        self.handed_off = False

    def _check(self):
        if self.uncertain: raise ValueError('Previous write outcome unknown; inspect basket manually before restarting')
        if self.handed_off: raise ValueError('Basket handed off to human; no further writes from this session')

    def view(self):
        if self.data is None: return {'status': 'no_remote_basket', 'order_placed': False, 'payment_completed': False, 'write_outcome_unknown': self.uncertain}
        return {**summarize(self.data), 'write_outcome_unknown': self.uncertain, 'handed_off': self.handed_off, 'synced_with_justeat': not self.uncertain}

    async def _write(self, payload, cookies, *, create=False):
        try:
            data = await (self.api.create(payload, cookies) if create else self.api.update(self.data['BasketId'], payload, cookies))
            summarize(data)  # fail closed on changed schema
            if not create and data['BasketId'] != self.data['BasketId']: raise ApiError('Unexpected basket ID')
            self.data = data
        except Exception:
            self.uncertain = True
            raise
        return self.view()

    def _update_base(self):
        return {'basketId': self.data['BasketId'], 'orderDetails': {'location': {'geoLocation': {'value': self.geo}}}}

    def _same_location(self, cookies):
        if self.uses_saved_location and location(cookies) != self.geo:
            raise ValueError('Delivery location changed; do not modify this basket')
        if session_identity(cookies) != self.session:
            raise ValueError('Credentials changed; start a new MCP session after checking the basket')

    async def add(self, restaurant_url, menu, variation_id, quantity=1, modifiers=None, customer_notes='',
                  menu_group_id=None, delivery_coordinates: tuple[float, float] | None = None):
        async with self.lock:
            self._check()
            if not menu.get('cdn_complete'): raise ValueError('Menu incomplete')
            slug = restaurant_slug(restaurant_url)
            product, p = make_product(menu, variation_id, quantity, modifiers, customer_notes)
            group = choose_group(menu, p, menu_group_id or (self.data['MenuGroupId'] if self.data else None))
            explicit_geo = checked_location(*delivery_coordinates) if delivery_coordinates is not None else None
            if self.data is None:
                cookies = await self.api.cookies(restaurant_url)
                self.uses_saved_location = explicit_geo is None
                self.geo = location(cookies) if self.uses_saved_location else explicit_geo
                self.session = session_identity(cookies)
                payload = {'deals': [], 'products': [product], 'orderDetails': {'location': {'geoLocation': self.geo}},
                           'menuGroupId': group, 'restaurantSeoName': slug, 'serviceType': 'delivery', 'consents': []}
                return await self._write(payload, cookies, create=True)
            if slug != self.data['RestaurantSeoName'] or str(menu['restaurant_id']) != str(self.data['RestaurantId']):
                raise ValueError('Basket already belongs to a different restaurant')
            if explicit_geo is not None and explicit_geo != self.geo:
                raise ValueError('Delivery location changed; do not modify this basket')
            cookies = await self.api.cookies()
            self._same_location(cookies)
            payload = {**self._update_base(), 'deal': {'added': []}, 'product': {'added': [product]},
                       'selectedServiceType': {'date': timestamp(), 'value': 'delivery'},
                       'consents': [], 'restaurantSeoName': slug}
            return await self._write(payload, cookies)

    def _line(self, line_id):
        identifier(line_id)
        if self.data is None: raise ValueError('No remote basket')
        for line in self.data['BasketSummary']['Products']:
            if line_id in line['BasketProductIds']:
                if len(line['BasketProductIds']) != 1:
                    raise ValueError('Grouped basket line; exact per-line quantity is ambiguous')
                return line
        raise ValueError('Unknown basket product ID')

    async def set_quantity(self, line_id, quantity):
        async with self.lock:
            self._check(); checked_quantity(quantity)
            line = self._line(line_id)
            cookies = await self.api.cookies(); self._same_location(cookies)
            if quantity == line['Quantity']: return self.view()
            groups = [{'modifierGroupId': g['ModifierGroupId'], 'modifiers': [{'modifierId': m['ModifierId'], 'quantity': m['Quantity']} for m in g['Modifiers']]} for g in line.get('ModifierGroups', [])]
            entry = {'date': timestamp(), 'basketProductId': line_id,
                     'quantity': {'change': quantity - line['Quantity'], 'total': quantity},
                     'modifierGroups': groups, 'dealGroups': [], 'customerNotes': line.get('CustomerNotes', '')}
            return await self._write({**self._update_base(), 'product': {'updated': [entry]}}, cookies)

    async def remove(self, line_id):
        async with self.lock:
            self._check(); self._line(line_id)
            cookies = await self.api.cookies(); self._same_location(cookies)
            entry = {'date': timestamp(), 'basketProductId': line_id, 'modifierGroups': [], 'dealGroups': []}
            return await self._write({'basketId': self.data['BasketId'], 'product': {'removed': [entry]}}, cookies)

    async def refresh(self):
        async with self.lock:
            if self.data is None or self.handed_off: return self.view()
            cookies = await self.api.cookies(); self._same_location(cookies)
            data = await self.api.get(self.data['BasketId'], cookies)
            summarize(data)
            if data['BasketId'] != self.data['BasketId']: raise ApiError('Unexpected basket ID')
            self.data = data
            # Keep the uncertainty flag after a failed mutation; user must reconcile before writing again.
            return self.view()

    async def handoff(self):
        async with self.lock:
            if self.uncertain: raise ValueError('Previous write outcome unknown; inspect basket manually before restarting')
            if self.data is None or not self.data['BasketSummary']['Products'] or self.data['IsOrderable'] is not True:
                raise ValueError('Basket empty or not orderable')
            cookies = await self.api.cookies(); self._same_location(cookies)
            data = await self.api.get(self.data['BasketId'], cookies)
            summarize(data)
            if data['BasketId'] != self.data['BasketId']: raise ApiError('Unexpected basket ID')
            self.data = data
            if not data['BasketSummary']['Products'] or data['IsOrderable'] is not True:
                raise ValueError('Basket no longer orderable')
            authenticated = has_login_cookies(cookies)
            if authenticated:
                await self.api.checkout_options(self.data['BasketId'], cookies)
            self.handed_off = True
            return {**self.view(), 'status': 'manual_browser_handoff_required',
                    'checkout_url': CHECKOUT_PAGE, 'checkout_options_reachable': authenticated,
                    'guest_session': not authenticated,
                    'browser_basket_link_verified': False, 'requires_human_action': True,
                    'warning': 'Open the browser session that contains this basket and verify its contents.'}
