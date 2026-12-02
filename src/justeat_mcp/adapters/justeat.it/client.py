"""Just Eat URL policy and HTTP client configuration."""
from urllib.parse import urlsplit

import httpx

from justeat_mcp.client import SiteClient, SiteError
from .auth import read_cookies

ALLOWED_HOSTS = {"www.justeat.it", "justeat.it"}


def ensure_allowed_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.port is not None:
        raise ValueError("Only HTTPS URLs on justeat.it or www.justeat.it are permitted")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not permitted")
    if parsed.path.startswith("//"):
        raise ValueError("Invalid URL path")
    return url


class JustEatClient(SiteClient):
    def __init__(self) -> None:
        super().__init__(validate_url=ensure_allowed_url, cookie_reader=read_cookies,
                         accept_language="it-IT,it;q=0.9,en;q=0.5", site_name="Just Eat")
