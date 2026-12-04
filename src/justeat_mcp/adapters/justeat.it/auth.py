"""Load a private JSON cookie map from disk without exposing credential values."""
from __future__ import annotations

import json
import os
from pathlib import Path

from justeat_mcp.cookies import load_cookie_json

AUTH_COOKIE_NAMES = {"je-at", "je-rt", "auth", "auth_session"}
DEFAULT_COOKIE_NAMES = ("je-at", "je-rt", "je-auser", "activeAddress")


def initialize_cookie_file() -> None:
    """Create a private empty cookie template once and configure its path."""
    filepath = os.getenv("JE_COOKIE_FILE", "").strip()
    path = Path(filepath).expanduser() if filepath else Path.cwd() / ".secrets" / "cookies.json"
    path = path.absolute()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(dict.fromkeys(DEFAULT_COOKIE_NAMES, ""), file, indent=2)
            file.write("\n")
    os.environ["JE_COOKIE_FILE"] = str(path)


def read_cookies() -> dict[str, str]:
    """Read a private JSON file specified by JE_COOKIE_FILE (empty when unset)."""
    filepath = os.getenv("JE_COOKIE_FILE", "").strip()
    return load_cookie_json(filepath, allow_empty=True) if filepath else {}


def has_login_cookies(cookies: dict[str, str]) -> bool:
    return bool(cookies.get('je-at') or cookies.get('je-rt'))


def auth_report() -> dict:
    cookies = read_cookies()
    names = sorted(cookies)
    return {
        "cookie_file_configured": bool(os.getenv("JE_COOKIE_FILE", "").strip()),
        "cookie_format": "json",
        "cookie_names": names,  # Names only, never values.
        "documented_login_cookies_present": sorted(name for name in AUTH_COOKIE_NAMES if cookies.get(name)),
        "guest_session_present": bool(cookies.get("je-auser")) and not has_login_cookies(cookies),
        "login_verified": False,  # Requires a verified account endpoint.
        "note": "Cookie presence does not establish a valid authenticated session.",
    }
