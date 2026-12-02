"""Public menu CDN integration; no account credentials are sent."""
from __future__ import annotations

import asyncio
import re
from copy import deepcopy
from urllib.parse import urlsplit

import httpx

from .next_catalog import menu_data

CDN = 'https://menu-globalmenucdn.justeat-int.com/'


def cdn_url(reference: str, suffix: str) -> str:
    if not isinstance(reference, str) or not re.fullmatch(r'[A-Za-z0-9._~-]+_' + suffix + r'\.json', reference):
        raise ValueError(f'Unexpected menu CDN {suffix} reference')
    return CDN + reference


def camel(value):
    if isinstance(value, dict):
        return {k[:1].lower() + k[1:]: camel(v) for k, v in value.items()}
    if isinstance(value, list):
        return [camel(x) for x in value]
    return value


def merge_menu(state: dict, items: dict, details: dict) -> dict:
    state = deepcopy(state)
    cdn = state['menu']['restaurant']['cdn']
    rows = items['Items']
    if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get('Id'), str) for r in rows):
        raise ValueError('Unexpected CDN Items structure')
    cdn['items'] = {r['Id']: camel(r) for r in rows}
    menu = menu_data(state)
    # Do not silently call a truncated/stale snapshot complete if CDN differs.
    referenced = {iid for g in cdn['restaurant']['menus'] for c in g['categories'] for iid in c['itemIds']}
    menu['cdn_missing_item_count'] = len(referenced - cdn['items'].keys())
    menu['cdn_item_count'] = len(rows)
    menu['cdn_complete'] = menu['cdn_missing_item_count'] == 0
    menu['quantity_restrictions'] = camel(items['QuantityRestrictions'])
    menu['modifier_groups'] = {g['Id']: camel(g) for g in details['ModifierGroups']}
    menu['modifier_sets'] = {s['Id']: camel(s['Modifier']) for s in details['ModifierSets']}
    menu['deal_groups'] = {g['Id']: camel(g) for g in details['DealGroups']}
    return menu


async def load_full_menu(state: dict) -> dict:
    restaurant = state['menu']['restaurant']['cdn']['restaurant']
    urls = [cdn_url(restaurant['itemsUrl'], 'items'), cdn_url(restaurant['itemDetailsUrl'], 'itemDetails')]
    async with httpx.AsyncClient(timeout=25, follow_redirects=False, headers={'Accept': 'application/json', 'Origin': 'https://www.justeat.it', 'Referer': 'https://www.justeat.it/'}) as client:
        async def fetch(url):
            response = await client.get(url)
            response.raise_for_status()
            if 'json' not in response.headers.get('content-type','').lower() or len(response.content) > 12_000_000:
                raise ValueError('Unexpected menu CDN response')
            return response.json()
        items, details = await asyncio.gather(*(fetch(u) for u in urls))
    return merge_menu(state, items, details)


def product_options(menu: dict, variation_id: str) -> dict:
    product = next((p for p in menu['products'] if p['variation_id'] == variation_id), None)
    if product is None:
        raise ValueError('Unknown variation ID')
    groups, missing = [], []
    for gid in product['modifier_group_ids']:
        group = menu['modifier_groups'].get(gid)
        if group is None:
            missing.append(gid)
            continue
        options = []
        for sid in group['modifiers']:
            modifier = menu['modifier_sets'].get(sid)
            if modifier is None:
                missing.append(sid)
                continue
            options.append({'modifier_set_id': sid, 'modifier_id': modifier['id'], 'name': modifier['name'], 'addition_price_eur': modifier.get('additionPrice'), 'remove_price_eur': modifier.get('removePrice'), 'default_choices': modifier.get('defaultChoices'), 'min_choices': modifier.get('minChoices'), 'max_choices': modifier.get('maxChoices')})
        groups.append({'id': gid, 'name': group['name'], 'min_choices': group['minChoices'], 'max_choices': group['maxChoices'], 'options': options})
    return {'product': product, 'modifier_groups': groups, 'missing_option_references': missing, 'deal_groups': [menu['deal_groups'].get(gid) for gid in product.get('deal_group_ids', [])], 'availability_verified': False}
