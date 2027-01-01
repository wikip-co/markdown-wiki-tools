"""Frontmatter, route uniqueness, and Markdown footnote linting."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from .frontmatter import coerce_tags
from .models import ArticleRecord, LintIssue

_FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:", re.MULTILINE)
_FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\](?!:)")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def _strip_fenced_code_blocks(body: str) -> str:
    kept: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in body.splitlines():
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if not fence_char:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and line.strip() == marker:
                fence_char = ""
                fence_len = 0
                continue
        if not fence_char:
            kept.append(line)
    return "\n".join(kept)


def lint_articles(
    articles: Sequence[ArticleRecord],
    *,
    require_tags: bool = True,
    check_footnotes: bool = True,
    check_routes: bool = True,
    limit: int = 0,
) -> dict[str, Any]:
    issues: list[LintIssue] = []
    route_owners: dict[str, list[str]] = defaultdict(list)

    for art in articles:
        route_owners[art.route_key.lower()].append(art.path)

    duplicate_routes = {
        route: paths for route, paths in route_owners.items() if len(paths) > 1
    }

    for art in articles:
        file_issues: list[str] = []

        if art.frontmatter_error:
            file_issues.append(f"invalid_frontmatter:{art.frontmatter_error}")
        else:
            raw_title = art.metadata.get("title")
            if not isinstance(raw_title, str) or not raw_title.strip():
                file_issues.append("missing_or_invalid_title")

            raw_tags = art.metadata.get("tags")
            if raw_tags is None:
                if require_tags:
                    file_issues.append("missing_tags")
            elif not isinstance(raw_tags, list):
                file_issues.append("tags_not_list")
            else:
                seen: set[str] = set()
                dups: list[str] = []
                for tag in coerce_tags(raw_tags):
                    low = tag.lower()
                    if low in seen and tag not in dups:
                        dups.append(tag)
                    seen.add(low)
                if dups:
                    file_issues.append(f"duplicate_tags:{', '.join(dups)}")

        if not art.body.strip():
            file_issues.append("empty_body")

        if check_routes and art.route_key.lower() in duplicate_routes:
            peers = [p for p in duplicate_routes[art.route_key.lower()] if p != art.path]
            file_issues.append(f"duplicate_route:{art.route_key} ({', '.join(peers[:3])})")

        if check_footnotes and art.body:
            prose = _strip_fenced_code_blocks(art.body)
            defined = set(_FOOTNOTE_DEF_RE.findall(prose))
            referenced = set(_FOOTNOTE_REF_RE.findall(prose))
            missing_defs = sorted(referenced - defined)
            unused_defs = sorted(defined - referenced)
            if missing_defs:
                file_issues.append(f"undefined_footnotes:{','.join(missing_defs[:5])}")
            if unused_defs:
                file_issues.append(f"unused_footnotes:{','.join(unused_defs[:5])}")

        if file_issues:
            issues.append(LintIssue(path=art.path, issues=file_issues))

    shown = issues[:limit] if limit > 0 else issues
    return {
        "scanned_files": len(articles),
        "issue_count": len(issues),
        "files": [item.to_dict() for item in shown],
    }
