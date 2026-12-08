"""CLI for env:// materialization."""

from __future__ import annotations

import argparse
import json
import sys
from importlib.metadata import PackageNotFoundError, version as dist_version
from pathlib import Path

from uri2env.materialize import materialize_uri


def _package_version() -> str:
    version_file = Path(__file__).resolve().parents[2] / "VERSION"
    if version_file.is_file():
        text = version_file.read_text(encoding="utf-8").strip()
        if text:
            return text
    try:
        return dist_version("nlp2env")
    except PackageNotFoundError:
        return "0.1.6"


def main(argv: list[str] | None = None) -> int:
    try:
        from .autoupdate import check_for_updates
        check_for_updates("nlp2env")
    except Exception:
        pass
    parser = argparse.ArgumentParser(prog="uri2env", description="Materialize env:// URI to .env")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {_package_version()}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    mat = sub.add_parser("materialize", help="Write env keys from env:// URI")
    mat.add_argument("--uri", required=True, help="env:// URI")
    mat.add_argument("--dest", default="", help="Override destination .env path")

    args = parser.parse_args(argv)
    if args.cmd == "materialize":
        result = materialize_uri(args.uri, dest=args.dest or None)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.ok else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
