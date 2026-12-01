#!/usr/bin/env python3
"""Print redacted response metadata; never display raw headers or page text."""
import hashlib
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
for mode in ("anonymous", "cookies"):
    header_path, html_path = root / (mode + ".headers"), root / (mode + ".html")
    if not header_path.exists() or not html_path.exists():
        print(mode, "not available")
        continue
    header = header_path.read_text(encoding="utf8", errors="replace")
    page = html_path.read_bytes()
    statuses = re.findall(r"^HTTP/\S+\s+(\d+)", header, flags=re.MULTILINE)
    title = re.search(rb"<title[^>]*>(.*?)</title>", page, flags=re.IGNORECASE | re.DOTALL)
    title_text = re.sub(rb"\s+", b" ", title.group(1)).decode("utf8", "replace")[:120] if title else "n/a"
    # Titles may contain account-specific information; print only generic classifications.
    print(f"{mode}: http_statuses={statuses}, bytes={len(page)}, sha256={hashlib.sha256(page).hexdigest()[:16]}")
    print(f"  title_present={bool(title)}, cloudflare_challenge={b'just a moment' in page.lower() or b'cf-chl' in page.lower()}")
    print(f"  has_next_data={b'__NEXT_DATA__' in page}, appears_restaurant_page={b'restaurants-' in page}")
    names = re.findall(r"^set-cookie:\s*([^=;\s]+)", header, flags=re.IGNORECASE | re.MULTILINE)
    print(f"  set_cookie_names={sorted(set(names))}")
