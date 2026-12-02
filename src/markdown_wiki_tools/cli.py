from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from .index import load_articles
from .lint import lint_articles
from .refs import check_reference
from .search import SEARCH_FIELD_WEIGHTS, match_candidates, search_articles
from .tags import audit_tags, collect_tags, suggest_tags


def _package_version() -> str:
    try:
        return version("markdown-wiki-tools")
    except PackageNotFoundError:
        return "0.1.0"


def _emit_json(payload: dict[str, Any], *, compact: bool, stream: Any) -> None:
    if compact:
        print(json.dumps(payload, separators=(",", ":")), file=stream)
    else:
        print(json.dumps(payload, indent=2), file=stream)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=argparse.SUPPRESS, help="Markdown repository root directory (default: .).")
    common.add_argument("--domain", default=argparse.SUPPRESS, help="Optional subdirectory scope within the repo.")
    common.add_argument("--cache", default=argparse.SUPPRESS, help="Optional SQLite incremental cache path.")
    common.add_argument("--compact", action="store_true", default=argparse.SUPPRESS, help="Compact JSON output.")

    parser = argparse.ArgumentParser(
        prog="markdown-wiki-tools",
        description="Index, search, match, lint, audit tags, and check duplicate citations across Markdown wikis.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_package_version()}")
    parser.add_argument("--repo", default=".", help="Markdown repository root directory (default: .).")
    parser.add_argument("--domain", default=None, help="Optional subdirectory scope within the repo.")
    parser.add_argument("--cache", default=None, help="Optional SQLite incremental cache path.")
    parser.add_argument("--compact", action="store_true", default=False, help="Compact JSON output.")

    sub = parser.add_subparsers(dest="command", required=True)

    # search
    search_p = sub.add_parser("search", parents=[common], help="Search Markdown articles with weighted fields.")
    search_p.add_argument("query", help="Search query string.")
    search_p.add_argument("--mode", default="all", choices=("all", "any", "phrase"), help="Match mode (default: all).")
    search_p.add_argument(
        "--fields",
        help=f"Comma-separated fields to search ({','.join(SEARCH_FIELD_WEIGHTS)}).",
    )
    search_p.add_argument("--limit", type=int, default=20, help="Max results (default: 20).")

    # match
    match_p = sub.add_parser("match", parents=[common], help="Rank candidate wiki articles for an incoming document.")
    match_p.add_argument("--title", default="", help="Incoming document title.")
    match_p.add_argument("--text", default="", help="Incoming abstract/body text.")
    match_p.add_argument("--text-file", help="Optional path to read incoming text from.")
    match_p.add_argument("--hint", default="", help="Optional topic/alert hint.")
    match_p.add_argument("--limit", type=int, default=10, help="Max candidate matches (default: 10).")

    # lint
    lint_p = sub.add_parser("lint", parents=[common], help="Lint YAML frontmatter, routes, and footnotes.")
    lint_p.add_argument("--no-require-tags", action="store_true", help="Allow articles without tags.")
    lint_p.add_argument("--no-footnotes", action="store_true", help="Skip footnote ref/definition checks.")
    lint_p.add_argument("--no-routes", action="store_true", help="Skip duplicate route/permalink checks.")
    lint_p.add_argument("--limit", type=int, default=0, help="Cap reported files (0 = unlimited).")
    lint_p.add_argument("--fail-on-issues", action="store_true", help="Exit 1 if any lint issues are found.")

    # tags
    tags_p = sub.add_parser("tags", parents=[common], help="List tag frequencies or suggest similar tags.")
    tags_p.add_argument("--suggest", help="Suggest existing tags similar to this query.")
    tags_p.add_argument("--limit", type=int, default=50, help="Max tags to return (default: 50).")

    # audit-tags
    audit_p = sub.add_parser("audit-tags", parents=[common], help="Find case/punctuation tag variants.")
    audit_p.add_argument("--include-all", action="store_true", help="Include canonical tags with no variants.")
    audit_p.add_argument("--limit", type=int, default=0, help="Max groups to return (0 = unlimited).")

    # check-ref
    ref_p = sub.add_parser("check-ref", parents=[common], help="Check if a URL, DOI, PMID, or PMC ID is already cited.")
    ref_p.add_argument("identifier", help="URL, DOI, PMID, PMC ID, or reference title.")
    ref_p.add_argument("--limit", type=int, default=20, help="Max hits to return (default: 20).")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    compact: bool = args.compact

    try:
        articles = load_articles(args.repo, domain=args.domain, cache_db=args.cache)

        if args.command == "search":
            fields = (
                [f.strip() for f in args.fields.split(",") if f.strip()]
                if args.fields
                else None
            )
            matches = search_articles(
                articles,
                args.query,
                match_mode=args.mode,
                fields=fields,
                limit=args.limit,
            )
            _emit_json(
                {
                    "ok": True,
                    "result": {
                        "query": args.query,
                        "mode": args.mode,
                        "count": len(matches),
                        "matches": matches,
                    },
                },
                compact=compact,
                stream=sys.stdout,
            )
            return 0

        if args.command == "match":
            body_text = args.text
            if args.text_file:
                body_text = Path(args.text_file).expanduser().read_text(encoding="utf-8", errors="replace")
            matches = match_candidates(
                articles,
                title=args.title,
                text=body_text,
                hint=args.hint,
                limit=args.limit,
            )
            _emit_json(
                {"ok": True, "result": {"count": len(matches), "matches": matches}},
                compact=compact,
                stream=sys.stdout,
            )
            return 0

        if args.command == "lint":
            report = lint_articles(
                articles,
                require_tags=not args.no_require_tags,
                check_footnotes=not args.no_footnotes,
                check_routes=not args.no_routes,
                limit=args.limit,
            )
            has_issues = report["issue_count"] > 0
            ok = not (args.fail_on_issues and has_issues)
            _emit_json({"ok": ok, "result": report}, compact=compact, stream=sys.stdout)
            return 0 if ok else 1

        if args.command == "tags":
            counts = collect_tags(articles)
            if args.suggest:
                suggestions = suggest_tags(counts, args.suggest, limit=args.limit)
                payload = {
                    "query": args.suggest,
                    "total_unique_tags": len(counts),
                    "suggestions": suggestions,
                }
            else:
                ordered = sorted(
                    ({"tag": t, "count": c} for t, c in counts.items()),
                    key=lambda x: (-x["count"], x["tag"].lower()),
                )
                if args.limit > 0:
                    ordered = ordered[: args.limit]
                payload = {
                    "total_unique_tags": len(counts),
                    "total_tag_usages": sum(counts.values()),
                    "tags": ordered,
                }
            _emit_json({"ok": True, "result": payload}, compact=compact, stream=sys.stdout)
            return 0

        if args.command == "audit-tags":
            report = audit_tags(articles, include_all=args.include_all, limit=args.limit)
            _emit_json({"ok": True, "result": report}, compact=compact, stream=sys.stdout)
            return 0

        if args.command == "check-ref":
            report = check_reference(articles, args.identifier, limit=args.limit)
            _emit_json({"ok": True, "result": report}, compact=compact, stream=sys.stdout)
            return 0

        raise ValueError(f"Unknown command: {args.command}")
    except Exception as exc:
        _emit_json({"ok": False, "error": str(exc)}, compact=compact, stream=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
