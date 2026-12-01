#!/usr/bin/env python3
"""Offline, deliberately redacted inventory of Just Eat requests from a Firefox/Chrome HAR.

DO NOT upload a raw HAR. HAR often holds auth headers, CSRF, delivery addresses,
cart contents, customer identifiers, personal data and payment metadata.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

KEYWORDS = ("restaurants", "search", "menu", "catalog", "basket", "cart", "checkout", "order", "customer", "auth", "account")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("har", type=Path)
    parser.add_argument("--all", action="store_true", help="Include all justeat.it hostnames/paths, still scrub credentials")
    a = parser.parse_args()
    payload = json.loads(a.har.read_text(encoding="utf8"))
    entries = payload.get("log", {}).get("entries", [])
    output = Counter()
    for entry in entries:
        req = entry.get("request", {})
        parsed = urlsplit(req.get("url", ""))
        if not (parsed.hostname or "").endswith((".justeat.it", ".justeattakeaway.com")) and parsed.hostname not in {"justeat.it", "justeattakeaway.com"}:
            continue
        # Query strings, headers, request bodies and response bodies are deliberately discarded.
        if not a.all and not any(k in parsed.path.lower() for k in KEYWORDS):
            continue
        method = req.get("method", "GET")
        status = entry.get("response", {}).get("status", 0)
        output[(method, parsed.hostname, parsed.path, status)] += 1
    for (method, host, path, status), count in output.most_common():
        print(f"{count:3}x {method:6} {status:3} {host}{path}")
    print(f"Unique endpoint/status combinations: {len(output)}")


if __name__ == "__main__":
    main()
