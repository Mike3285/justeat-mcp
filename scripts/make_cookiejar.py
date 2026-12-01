#!/usr/bin/env python3
"""Convert a private JSON cookie map into a temporary curl Netscape jar for www.justeat.it.

This cannot preserve source attributes (domain, expiry, SameSite, HttpOnly).
Only use for local diagnostics on https://www.justeat.it.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from justeat_mcp.auth import load_cookie_json  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    inp, out = Path(args.input), Path(args.output)
    if out.exists() and out.stat().st_mode & 0o077:
        sys.exit("Refusing insecure output cookie jar")
    cookies = load_cookie_json(inp)
    if not cookies:
        sys.exit("No usable cookies found")
    lines = ["# Netscape HTTP Cookie File", "# Generated locally. Never share this file."]
    for key, value in cookies.items():
        if any(c in key + value for c in "\r\n\t"):
            sys.exit("Invalid tab/newline inside cookie")
        lines.append(f"www.justeat.it\tFALSE\t/\tTRUE\t0\t{key}\t{value}")
    fd = os.open(out, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Created jar with {len(cookies)} cookie names (values hidden)")


if __name__ == "__main__":
    main()
