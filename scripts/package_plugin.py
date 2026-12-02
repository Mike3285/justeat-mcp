#!/usr/bin/env python3
"""Build a minimal plugin ZIP without local secrets or runtime data."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist" / "justeat-mcp-plugin.zip"
FILES = ("plugin.json", "mcp.json", "pyproject.toml", "uv.lock", "README.md")


def main() -> None:
    OUTPUT.parent.mkdir(exist_ok=True)
    with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, name)
        for path in sorted((ROOT / "src" / "justeat_mcp").rglob("*.py")):
            if "tests" not in path.relative_to(ROOT).parts:
                archive.write(path, path.relative_to(ROOT))
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    main()
