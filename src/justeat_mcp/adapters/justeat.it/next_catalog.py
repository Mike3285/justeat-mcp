"""Parse the observed Just Eat Next.js state. No network or credentials."""
from __future__ import annotations

import json
import re
from justeat_mcp.text import normalize, matches
from decimal import Decimal
from urllib.parse import quote

_NEXT = re.compile(r'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script\s*>', re.S | re.I)


def state_from_html(html: str) -> dict | None:
    match = _NEXT.search(html)
    if not match:
        return None
    return json.loads(match.group(1))["props"]["appProps"]["preloadedState"]


def cents(value):
    return None if value is None else float(Decimal(str(value)) / 100)


def restaurant_rows(state: dict) -> list[dict]:
    listing = state['discovery']['restaurantList']
    rows = []
    for rid in listing['restaurantIds']:
        r = listing['restaurantData'][rid]
        fee = r.get('deliveryFees') or {}
        low_order = fee.get('byMinOrder') or {}
        low_fee = fee.get('byMinFee') or {}
        high_fee = fee.get('byMaxFee') or {}
        rating = r.get('rating') or {}
        eta = r.get('deliveryEtaMinutes') or {}
        cuisine = r.get('cuisines') or []
        rows.append({
            'id': str(rid), 'name': r['name'],
            'url': 'https://www.justeat.it/restaurants-' + quote(r['uniqueName'], safe='-._~') + '/menu',
            'cuisines': list(dict.fromkeys(c['name'] for c in cuisine)),
            'cuisine_ids': list(dict.fromkeys(c['uniqueName'] for c in cuisine)),
            'rating': rating.get('starRating'), 'review_count': rating.get('count'),
            'distance_meters': r.get('driveDistanceMeters'),
            'delivery_eta_min': eta.get('rangeLower', eta.get('approximate')),
            'delivery_eta_max': eta.get('rangeUpper', eta.get('approximate')),
            'is_open_for_delivery': r.get('isOpenNowForDelivery'),
            'is_open_for_collection': r.get('isOpenNowForCollection'),
            'supports_delivery': r.get('isDelivery'),
            'minimum_order_eur': cents(low_order.get('minimumAmount')),
            'fee_at_minimum_order_eur': cents(low_order.get('fee')),
            'minimum_delivery_fee_eur': cents(low_fee.get('fee')),
            'maximum_delivery_fee_eur': cents(high_fee.get('fee')),
            'free_delivery_from_eur': cents(low_fee.get('minimumAmount')) if low_fee.get('fee') == 0 else None,
            'promotions': [d.get('description') for d in r.get('deals') or [] if d.get('description')],
            'address': {k: (r.get('address') or {}).get(k) for k in ('city','firstLine','postalCode')},
        })
    return rows


def filter_restaurants(rows, query='', cuisine=None, min_rating=None, open_now=False, max_delivery_minutes=None, max_minimum_order=None, max_delivery_fee=None, free_delivery=False, sort_by='relevance'):
    def within(value, bound):
        return bound is None or (value is not None and value <= bound)
    selected = [r for r in rows if matches(query, r['name'], *r['cuisines'], *r['cuisine_ids'])
        and (cuisine is None or matches(cuisine, *r['cuisines'], *r['cuisine_ids']))
        and (not open_now or r['is_open_for_delivery'] is True)
        and (min_rating is None or (r['rating'] is not None and r['rating'] >= min_rating))
        and within(r['delivery_eta_max'], max_delivery_minutes)
        and within(r['minimum_order_eur'], max_minimum_order)
        and within(r['fee_at_minimum_order_eur'], max_delivery_fee)
        and (not free_delivery or r['fee_at_minimum_order_eur'] == 0)]
    keys = {'rating': ('rating', -1), 'delivery_time': ('delivery_eta_max', 1), 'delivery_fee': ('fee_at_minimum_order_eur', 1), 'distance': ('distance_meters', 1), 'minimum_order': ('minimum_order_eur', 1)}
    if sort_by != 'relevance':
        if sort_by not in keys: raise ValueError(f'Unsupported sort_by: {sort_by}')
        key, sign = keys[sort_by]
        selected.sort(key=lambda r: (r[key] is None, sign * (r[key] or 0)))
    return selected


def menu_data(state: dict) -> dict:
    cdn = state['menu']['restaurant']['cdn']
    restaurant = cdn['restaurant']
    items = {**(cdn.get('truncatedItems') or {}), **(cdn.get('items') or {})}
    membership = {}
    groups = restaurant['menus']
    for group in groups:
        for category in group['categories']:
            for iid in category['itemIds']:
                membership.setdefault(iid, {})[category['id']] = category['name']
    products = []
    for iid in membership:
        item = items.get(iid)
        if not item: continue
        for v in item.get('variations') or []:
            if v.get('basePrice') is None or v.get('dealOnly'): continue
            varname = v.get('name') or ''
            products.append({
                'id': v['id'], 'item_id': iid, 'variation_id': v['id'],
                'name': item['name'] + (' - ' + varname if varname else ''),
                'description': item.get('description') or '',
                'price_eur': str(Decimal(str(v['basePrice'])).quantize(Decimal('0.01'))),
                'categories': list(membership[iid].values()),
                'menu_group_ids': v.get('menuGroupIds') or [],
                'modifier_group_ids': v.get('modifierGroupsIds') or [],
                'deal_group_ids': v.get('dealGroupsIds') or [],
                'restrictions': v.get('restrictions') or item.get('restrictions') or [],
                'has_variable_price': bool(item.get('hasVariablePrice')),
                'restricted_or_variable': bool(v.get('restrictions') or item.get('restrictions') or item.get('hasVariablePrice')),
                'options_may_be_required': bool(v.get('modifierGroupsIds') or v.get('dealGroupsIds') or v.get('restrictions') or item.get('restrictions') or item.get('hasVariablePrice')),
            })
    return {'restaurant_id': restaurant['restaurantId'], 'menu_version': restaurant.get('menuVersion'),
        'referenced_item_count': len(membership), 'loaded_item_count': len(set(membership) & items.keys()),
        'missing_item_count': len(set(membership) - items.keys()), 'products': products,
        'menu_group_count': len(groups), 'menu_groups': [{k: g.get(k) for k in ('menuGroupId', 'serviceTypes', 'schedules')} for g in groups], 'availability_verified': False,
        'cdn_references': {k: restaurant.get(k) for k in ('itemsUrl','itemDetailsUrl','truncatedUrl')}}


def join_native_search(payload: dict, rows: list[dict]) -> list[dict]:
    """Join captured native search results with the area catalog; does not call an API."""
    index = {r['id']: r for r in rows}
    return [{'restaurant_id': str(hit['restaurantId']), 'restaurant': index.get(str(hit['restaurantId'])),
        'products': [{'id': p['productId'], 'name': p['fullName'], 'price_minor': p.get('price'), 'currency': payload['currencyCode']}
                     for p in hit.get('products', [])]} for hit in payload['restaurants']]
