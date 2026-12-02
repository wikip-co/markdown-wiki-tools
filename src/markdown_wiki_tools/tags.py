"""Tag inventory, suggestions, and variant auditing."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Any

from .frontmatter import normalize_text
from .models import ArticleRecord


def collect_tags(articles: Sequence[ArticleRecord]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for article in articles:
        for tag in article.tags:
            counts[tag] += 1
    return counts


def suggest_tags(
    tag_counts: Counter[str],
    query: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    norm_q = normalize_text(query)
    if not norm_q:
        return []
    scored: list[dict[str, Any]] = []
    for tag, count in tag_counts.items():
        norm_tag = normalize_text(tag)
        if not norm_tag:
            continue
        if norm_q == norm_tag:
            sim = 1.0
        elif norm_q in norm_tag or norm_tag in norm_q:
            sim = 0.85
        else:
            sim = SequenceMatcher(None, norm_q, norm_tag).ratio()
        if sim >= 0.45:
            scored.append({"tag": tag, "count": count, "similarity": round(sim, 3)})
    scored.sort(key=lambda item: (-item["similarity"], -item["count"], item["tag"].lower()))
    return scored[: max(1, limit)]


def audit_tags(
    articles: Sequence[ArticleRecord],
    *,
    include_all: bool = False,
    limit: int = 0,
) -> dict[str, Any]:
    """Detect case/punctuation tag variants that normalize to the same canonical key."""
    groups: dict[str, dict[str, Any]] = {}
    for article in articles:
        for tag in article.tags:
            key = normalize_text(tag)
            if not key:
                continue
            grp = groups.setdefault(
                key,
                {"normalized": key, "variants": Counter(), "paths": set(), "total": 0},
            )
            grp["variants"][tag] += 1
            grp["paths"].add(article.path)
            grp["total"] += 1

    conflicts: list[dict[str, Any]] = []
    for grp in groups.values():
        if len(grp["variants"]) < 2 and not include_all:
            continue
        sorted_variants = sorted(
            ({"tag": t, "count": c} for t, c in grp["variants"].items()),
            key=lambda x: (-x["count"], x["tag"].lower()),
        )
        conflicts.append(
            {
                "normalized": grp["normalized"],
                "total": grp["total"],
                "suggested_canonical": sorted_variants[0]["tag"],
                "variants": sorted_variants,
                "example_paths": sorted(grp["paths"])[:5],
            }
        )

    conflicts.sort(key=lambda x: (-len(x["variants"]), -x["total"], x["normalized"]))
    if limit > 0:
        conflicts = conflicts[:limit]
    return {"group_count": len(conflicts), "groups": conflicts}
