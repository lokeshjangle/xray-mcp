"""
Mechanical proof that every _MANIFEST.md matches what's actually on disk, and that
the MCP server still imports and registers its tools cleanly.

Run: python check_readiness.py
Exits non-zero (with specifics) on drift, so a stale manifest is a build failure,
not a hope.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
IGNORE_NAMES = {".venv", "__pycache__", ".git", ".claude", ".pytest_cache"}


def _manifest_entries(manifest_file: Path) -> set[str]:
    text = manifest_file.read_text(encoding="utf-8")
    return {
        name
        for name in re.findall(r"^\|\s*`([^`]+)`", text, flags=re.MULTILINE)
        if name.rstrip("/") not in IGNORE_NAMES
    }


def _disk_entries(folder: Path) -> set[str]:
    return {
        p.name + ("/" if p.is_dir() else "")
        for p in folder.iterdir()
        if p.name not in IGNORE_NAMES
    }


def check_manifests() -> list[str]:
    problems = []
    for manifest_file in sorted(ROOT.rglob("_MANIFEST.md")):
        if any(part in IGNORE_NAMES for part in manifest_file.parts):
            continue
        folder = manifest_file.parent
        listed = _manifest_entries(manifest_file)
        actual = _disk_entries(folder)
        rel = folder.relative_to(ROOT)
        for name in sorted(actual - listed):
            problems.append(f"{rel}/{name}: on disk but not listed in {rel}/_MANIFEST.md")
        for name in sorted(listed - actual):
            problems.append(f"{rel}/{name}: listed in {rel}/_MANIFEST.md but missing on disk")
    return problems


def check_server_imports() -> list[str]:
    try:
        import xray
    except Exception as exc:  # noqa: BLE001 - report any import-time failure as a finding
        return [f"xray.py failed to import: {exc!r}"]

    tool_count = len(xray.mcp._tool_manager.list_tools())
    if tool_count == 0:
        return ["xray.py imported, but zero tools are registered on the mcp instance"]
    return []


def main() -> int:
    problems = check_manifests() + check_server_imports()

    if problems:
        print("READINESS CHECK FAILED:")
        for p in problems:
            print(f"  - {p}")
        return 1

    print("Readiness check passed: manifests match disk, server imports, tools registered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
