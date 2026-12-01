"""Polite public HTML retrieval; optional TRAWL fallback for public catalog only."""
from __future__ import annotations

import asyncio
import os
from urllib.parse import urljoin, urlsplit

import httpx

from .auth import read_cookies

AREA_URL = "https://www.justeat.it/area/34125-trieste"
ALLOWED_HOSTS = {"www.justeat.it", "justeat.it"}
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:134.0) "
    "Gecko/20100101 Firefox/134.0"
)


class SiteError(RuntimeError):
    pass


def ensure_allowed_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.port is not None:
        raise ValueError("Only HTTPS URLs on justeat.it or www.justeat.it are permitted")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not permitted")
    if parsed.path.startswith("//"):
        raise ValueError("Invalid URL path")
    return url


class JustEatClient:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self.trawl_url = os.getenv("TRAWL_URL", "").rstrip("/")

    async def get_html(self, url: str, *, public: bool = True) -> str:
        """Always public for catalog; auth cookies deliberately not sent to TRAWL."""
        ensure_allowed_url(url)
        async with self._lock:
            now = asyncio.get_running_loop().time()
            await asyncio.sleep(max(0.0, 1.5 - (now - self._last_request)))
            self._last_request = asyncio.get_running_loop().time()
            try:
                return await self._direct_get(url, public=public)
            except SiteError as e:
                if not public or not self.trawl_url or "challenge" not in str(e).lower():
                    raise
                return await self._trawl_get(url)

    async def _direct_get(self, url: str, *, public: bool) -> str:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "it-IT,it;q=0.9,en;q=0.5",
        }
        # httpx serializes the JSON name/value map to an HTTP Cookie header.
        # Never pass this map to TRAWL or to a cross-origin redirect.
        cookies = read_cookies() if not public else {}
        async with httpx.AsyncClient(timeout=25, follow_redirects=False, cookies=cookies) as client:
            for _ in range(5):
                resp = await client.get(url, headers=headers)
                if resp.status_code in {301, 302, 303, 307, 308}:
                    dest = urljoin(url, resp.headers.get("location", ""))
                    ensure_allowed_url(dest)  # Prevent credentials crossing domains.
                    url = dest
                    continue
                if resp.status_code in {403, 429, 503} or "just a moment" in resp.text[:3000].lower():
                    raise SiteError(f"Possible anti-bot challenge: HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    raise SiteError(f"Just Eat returned HTTP {resp.status_code}")
                if len(resp.content) > 12_000_000:
                    raise SiteError("HTML too large for this prototype")
                if "html" not in resp.headers.get("content-type", "").lower():
                    raise SiteError("Unexpected response content type")
                return resp.text
            raise SiteError("Too many redirects")

    async def _trawl_get(self, url: str) -> str:
        """For PUBLIC pages only. TRAWL's browser session is separate from the user's session."""
        async with httpx.AsyncClient(timeout=90) as client:
            resp = await client.post(
                self.trawl_url + "/v1",
                json={"cmd": "request.get", "url": url, "maxTimeout": 60000},
            )
            resp.raise_for_status()
            data = resp.json()
        solution = data.get("solution") or {}
        if data.get("status") != "ok" or not 200 <= int(solution.get("status", 0)) < 300:
            raise SiteError("TRAWL did not retrieve a valid public page")
        html = solution.get("response")
        if not isinstance(html, str) or not html:
            raise SiteError("TRAWL returned an empty page")
        return html
