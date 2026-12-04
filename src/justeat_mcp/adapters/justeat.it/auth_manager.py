"""Local OAuth token lifecycle; never expose tokens or refresh as MCP tools."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import tempfile
import time
from pathlib import Path
from uuid import UUID

import httpx
from justeat_mcp.client import USER_AGENT

from .auth import has_login_cookies, read_cookies

TOKEN_URL = 'https://auth.justeat.it/connect/token'
_lock = asyncio.Lock()


def claims(token):
    try:
        part = token.split('.')[1]
        data = json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))
        if not isinstance(data, dict): raise ValueError()
        return data
    except (ValueError, TypeError, IndexError, AttributeError):
        raise ValueError('Invalid JWT; update the private cookie JSON') from None


def session_identity(cookies):
    if not has_login_cookies(cookies):
        if not cookies.get('je-auser'):
            raise ValueError('Just Eat guest session is missing')
        return (None, None, cookies['je-auser'])
    # Unverified claims are used only for continuity checks, not login verification.
    data = claims(cookies.get('je-at', ''))
    if not data.get('iss') or not data.get('sub') or not cookies.get('je-auser'):
        raise ValueError('JWT missing identity fields or anonymous user cookie')
    return (data['iss'], data['sub'], cookies['je-auser'])


def remaining_seconds(cookies):
    try:
        return int(claims(cookies.get('je-at', ''))['exp']) - int(time.time())
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError('JWT expiration missing or invalid; update cookie JSON') from None


def _atomic_write(path, data):
    fd, tmp = tempfile.mkstemp(prefix='.cookies-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(data, out, ensure_ascii=True, indent=2)
            out.write('\n'); out.flush(); os.fsync(out.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


async def guest_cookies(restaurant_url: str, *, transport=None, reader=read_cookies) -> dict[str, str]:
    async with _lock:
        cookies = reader()
        if has_login_cookies(cookies):
            raise ValueError('Cookie file changed; retry with the configured session')
        if cookies.get('je-auser'):
            return cookies
        path = Path(os.environ['JE_COOKIE_FILE']).expanduser().resolve(strict=True)
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False, trust_env=False, transport=transport) as client:
                response = await client.get(restaurant_url, headers={'User-Agent': USER_AGENT, 'Accept-Language': 'it-IT'})
        except httpx.HTTPError:
            raise RuntimeError('Could not open a Just Eat guest session') from None
        if response.status_code != 200:
            raise RuntimeError(f'Just Eat guest session returned HTTP {response.status_code}')
        guest_id = response.cookies.get('je-auser')
        try:
            if not guest_id or str(UUID(guest_id)) != guest_id.lower():
                raise ValueError()
        except ValueError:
            raise RuntimeError('Just Eat did not issue a valid guest session cookie') from None
        if reader() != cookies:
            raise RuntimeError('Cookie file changed during guest initialization; retry with the current session')
        updated = {**cookies, 'je-auser': guest_id}
        _atomic_write(path, updated)
        return updated


async def fresh_cookies(*, transport=None, reader=read_cookies, margin=120):
    async with _lock:
        cookies = reader()
        if remaining_seconds(cookies) > margin:
            return cookies
        identity = session_identity(cookies)
        rt = cookies.get('je-rt')
        if not rt: raise ValueError('Refresh token missing; sign in again')
        path = Path(os.environ['JE_COOKIE_FILE']).expanduser().resolve(strict=True)
        try:
            async with httpx.AsyncClient(timeout=20, follow_redirects=False, trust_env=False, transport=transport) as client:
                resp = await client.post(TOKEN_URL, data={'client_id':'consumer_web_je','grant_type':'refresh_token','refresh_token':rt}, headers={'accept-tenant':'it','x-jet-application':'OneWeb','x-je-auser':cookies['je-auser'],'Origin':'https://www.justeat.it','Accept':'application/json'})
        except httpx.HTTPError:
            raise RuntimeError('Token refresh network failure; no automatic retry. Check session or sign in again.') from None
        if resp.status_code != 200:
            raise RuntimeError(f'Token refresh HTTP {resp.status_code}; sign in again and update cookie JSON')
        try:
            data = resp.json()
            updated = {**cookies, 'je-at':data['access_token'], 'je-rt':data.get('refresh_token',rt)}
            if not all(isinstance(updated[k],str) and updated[k] and not any(c in updated[k] for c in '\r\n\x00\t;') for k in ('je-at','je-rt')): raise ValueError()
            if session_identity(updated) != identity or remaining_seconds(updated) <= margin: raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError):
            raise RuntimeError('Unexpected token response or account change; sign in again') from None
        if reader() != cookies:
            raise RuntimeError('Cookie file changed during refresh; check current session before retrying')
        _atomic_write(path, updated)
        return updated
