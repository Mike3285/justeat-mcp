"""Throttled HTML retrieval with restricted redirects and public TRAWL fallback."""
from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from urllib.parse import urljoin

import httpx

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:134.0) "
    "Gecko/20100101 Firefox/134.0"
)


class SiteError(RuntimeError):
    pass


class SiteClient:
    def __init__(self, *, validate_url: Callable[[str], str], cookie_reader: Callable[[], dict[str, str]],
                 accept_language: str = "en", site_name: str = "Site") -> None:
        self.validate_url = validate_url
        self.cookie_reader = cookie_reader
        self.accept_language = accept_language
        self.site_name = site_name
        self._lock = asyncio.Lock()
        self._last_request = 0.0
        self.trawl_url = os.getenv("TRAWL_URL", "").rstrip("/")

    async def get_html(self, url: str, *, public: bool = True) -> str:
        """Always public for catalog; auth cookies deliberately not sent to TRAWL."""
        self.validate_url(url)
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
            "Accept-Language": self.accept_language,
        }
        # httpx serializes the JSON name/value map to an HTTP Cookie header.
        # Never pass this map to TRAWL or to a cross-origin redirect.
        cookies = self.cookie_reader() if not public else {}
        async with httpx.AsyncClient(timeout=25, follow_redirects=False, cookies=cookies) as client:
            for _ in range(5):
                resp = await client.get(url, headers=headers)
                if resp.status_code in {301, 302, 303, 307, 308}:
                    dest = urljoin(url, resp.headers.get("location", ""))
                    self.validate_url(dest)  # Prevent credentials crossing domains.
                    url = dest
                    continue
                if resp.status_code in {403, 429, 503} or "just a moment" in resp.text[:3000].lower():
                    raise SiteError(f"Possible anti-bot challenge: HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    raise SiteError(f"{self.site_name} returned HTTP {resp.status_code}")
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
