"""Command-line interface for agentprofile."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .core import (
    DEFAULT_STORE_DIR,
    current_profile,
    default_targets,
    diff_profiles,
    list_profiles,
    save_profile,
    use_profile,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentprofile",
        description="One-command profile switcher for AI coding agent and MCP configs.",
    )
    parser.add_argument(
        "--store-dir",
        type=Path,
        default=DEFAULT_STORE_DIR,
        help="Directory where profiles and backups are stored (default: ~/.agentprofile).",
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Project directory containing .mcp.json (default: current directory).",
    )
    parser.add_argument(
        "--home-dir",
        type=Path,
        default=None,
        help="Override home directory for Claude Desktop, Cursor, and Codex config discovery.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output JSON.")

    sub = parser.add_subparsers(dest="command", required=True)

    p_save = sub.add_parser("save", help="Save current agent/MCP configs as a named profile.")
    p_save.add_argument("name", help="Profile name (e.g. work, minimal, local).")

    p_use = sub.add_parser("use", help="Switch active agent/MCP configs to a saved profile.")
    p_use.add_argument("name", help="Profile name to activate.")

    sub.add_parser("list", help="List saved profiles.")

    p_diff = sub.add_parser("diff", help="Diff two saved profiles.")
    p_diff.add_argument("p1", help="First profile name.")
    p_diff.add_argument("p2", help="Second profile name.")

    sub.add_parser("current", help="Show the currently active profile.")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    targets = default_targets(project_dir=args.project_dir, home_dir=args.home_dir)

    try:
        if args.command == "save":
            res = save_profile(args.name, store_dir=args.store_dir, targets=targets)
            if args.as_json:
                print(json.dumps(res, indent=2))
            else:
                print(f"Saved profile '{res['name']}' ({len(res['saved_targets'])} targets: {', '.join(res['saved_targets']) or 'none'}).")
                for w in res["warnings"]:
                    print(f"WARNING: {w['message']}", file=sys.stderr)
            return 0

        if args.command == "use":
            res = use_profile(args.name, store_dir=args.store_dir, targets=targets)
            if args.as_json:
                print(json.dumps(res, indent=2))
            else:
                print(f"Switched to profile '{res['name']}' ({len(res['applied_targets'])} targets applied).")
                if res["backup_dir"]:
                    print(f"Backup saved to: {res['backup_dir']}")
                for w in res["warnings"]:
                    print(f"WARNING: {w['message']}", file=sys.stderr)
            return 0

        if args.command == "list":
            items = list_profiles(store_dir=args.store_dir)
            if args.as_json:
                print(json.dumps(items, indent=2))
            else:
                if not items:
                    print("No profiles saved yet.")
                else:
                    for item in items:
                        mark = "*" if item["active"] else " "
                        tgts = ", ".join(item["targets"]) or "empty"
                        print(f"{mark} {item['name']:20s}  [{tgts}]")
            return 0

        if args.command == "diff":
            res = diff_profiles(args.p1, args.p2, store_dir=args.store_dir)
            if args.as_json:
                print(json.dumps(res, indent=2))
            else:
                if not res["diffs"]:
                    print(f"Profiles '{args.p1}' and '{args.p2}' are identical.")
                else:
                    for key in res["changed_targets"]:
                        print(res["diffs"][key], end="")
            return 0

        if args.command == "current":
            res = current_profile(store_dir=args.store_dir)
            if args.as_json:
                print(json.dumps(res, indent=2))
            else:
                print(res["current"] or "(none)")
            return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
