"""Validate private JSON cookie maps independently of their provider."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

COOKIE_NAME_RE = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")


def load_cookie_json(filepath: str | os.PathLike[str], *, allow_empty: bool = False) -> dict[str, str]:
    """Read a JSON object of {cookie_name: cookie_value} from a private file.

    This is the on-disk format: no manual Cookie-header or Netscape-jar editing.
    Http clients may internally serialize cookies to comply with HTTP.
    """
    path = Path(filepath).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("Cookie file must refer to a regular JSON file")
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise PermissionError("Cookie JSON must be private: chmod 600 <file>")
    if path.stat().st_size > 128_000:
        raise ValueError("Cookie JSON file is unexpectedly large")
    try:
        raw = path.read_text(encoding="utf-8")
        payload = {} if allow_empty and not raw.strip() else json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Cookie file must contain a valid UTF-8 JSON object") from exc
    if not isinstance(payload, dict) or (not payload and not allow_empty):
        raise ValueError("Cookie JSON must be a non-empty object of name/value strings")
    for key, value in payload.items():
        if not isinstance(key, str) or not COOKIE_NAME_RE.fullmatch(key):
            raise ValueError("Invalid cookie name in JSON")
        if not isinstance(value, str):
            raise ValueError(f"Cookie {key!r} must have a string value")
        # Avoid header-control characters and characters that would corrupt a
        # Netscape cookie jar used for temporary curl diagnostics.
        if any(c in value for c in "\r\n\x00\t;") or any(ord(c) < 0x20 or ord(c) > 0x7e for c in value):
            raise ValueError(f"Invalid or non-ASCII cookie value for {key!r}")
    return payload

