#!/usr/bin/env python3
"""Offline scale benchmark for markdown-wiki-tools (cold/warm index, search, match, ref-dedup)."""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

from markdown_wiki_tools import (
    build_markdown_document,
    check_reference,
    lint_articles,
    load_articles,
    match_candidates,
    search_articles,
)


def _generate_synthetic_wiki(root: Path, count: int) -> None:
    domains = ("Natural Healing", "Nutrition", "Pharmacology", "Neuroscience")
    for d in domains:
        (root / d).mkdir(parents=True, exist_ok=True)
    for i in range(count):
        domain = domains[i % len(domains)]
        entity = f"Compound{i}"
        body = (
            f"**{entity}** is a bioactive phytochemical evaluated in clinical studies.\n\n"
            f"## Healing Properties\n\n"
            f"### Metabolic Health\n\n"
            f"- Demonstrated biomarker improvements in cohort {i}.[^1]\n\n"
            f"[^1]: **Title:** [Study {i} on {entity}](https://doi.org/10.1000/bench.{i})\n"
            f"**Copy:** https://pmc.ncbi.nlm.nih.gov/articles/PMC{1000000 + i}/\n"
        )
        doc = build_markdown_document(
            {
                "title": entity,
                "tags": ["Metabolic Health", f"Group {i % 25}", "Antioxidant" if i % 2 == 0 else "Anti-Inflammatory"],
            },
            body,
        )
        (root / domain / f"{entity}.md").write_text(doc, encoding="utf-8")


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def run_benchmark(num_articles: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="md-wiki-bench-") as tmp:
        tmp_path = Path(tmp)
        wiki_dir = tmp_path / "wiki"
        cache_db = tmp_path / "cache.db"
        _generate_synthetic_wiki(wiki_dir, num_articles)

        # 1. Cold index load (no cache)
        t0 = time.perf_counter()
        articles = load_articles(wiki_dir)
        cold_s = time.perf_counter() - t0

        # 2. Populate SQLite incremental cache + warm load
        t1 = time.perf_counter()
        load_articles(wiki_dir, cache_db=cache_db)
        cache_build_s = time.perf_counter() - t1

        t2 = time.perf_counter()
        load_articles(wiki_dir, cache_db=cache_db)
        warm_s = time.perf_counter() - t2

        # 3. Search latency
        search_ms: list[float] = []
        for q in ("compound42", "metabolic antioxidant", "group 10", "phytochemical", "compound199"):
            for _ in range(5):
                s0 = time.perf_counter()
                search_articles(articles, q, match_mode="all", limit=20)
                search_ms.append((time.perf_counter() - s0) * 1000.0)

        # 4. Entity match latency
        match_ms: list[float] = []
        for idx in (10, 125, 250, min(499, num_articles - 1)):
            for _ in range(5):
                m0 = time.perf_counter()
                match_candidates(articles, title=f"Clinical trial of Compound{idx} in adults", hint=f"Compound{idx}")
                match_ms.append((time.perf_counter() - m0) * 1000.0)

        # 5. Reference dedup scan latency
        ref_ms: list[float] = []
        for idx in (0, num_articles // 2, num_articles - 1):
            r0 = time.perf_counter()
            check_reference(articles, f"10.1000/bench.{idx}")
            ref_ms.append((time.perf_counter() - r0) * 1000.0)

        # 6. Full repo lint
        l0 = time.perf_counter()
        lint_articles(articles)
        lint_s = time.perf_counter() - l0

    return {
        "articles": num_articles,
        "cold_load_s": round(cold_s, 4),
        "cache_build_s": round(cache_build_s, 4),
        "warm_cache_load_s": round(warm_s, 4),
        "cache_speedup_x": round(cold_s / warm_s, 2) if warm_s > 0 else 0.0,
        "search_ms": {"p50": round(statistics.median(search_ms), 2), "p95": round(_percentile(search_ms, 95), 2)},
        "match_ms": {"p50": round(statistics.median(match_ms), 2), "p95": round(_percentile(match_ms, 95), 2)},
        "check_ref_ms": {"p50": round(statistics.median(ref_ms), 2), "p95": round(_percentile(ref_ms, 95), 2)},
        "full_lint_s": round(lint_s, 4),
    }


def render_markdown(r: dict[str, Any]) -> str:
    return (
        "# markdown-wiki-tools Scale Benchmark\n\n"
        f"Repository size: **{r['articles']}** Markdown articles.\n\n"
        "| Operation | Result |\n"
        "| --- | --- |\n"
        f"| Cold In-Memory Load | **{r['cold_load_s']} s** |\n"
        f"| Warm SQLite Incremental Cache Load | **{r['warm_cache_load_s']} s** (**{r['cache_speedup_x']}x** speedup) |\n"
        f"| Weighted Full-Text Search | p50: **{r['search_ms']['p50']} ms**, p95: **{r['search_ms']['p95']} ms** |\n"
        f"| Entity Candidate Match | p50: **{r['match_ms']['p50']} ms**, p95: **{r['match_ms']['p95']} ms** |\n"
        f"| Citation Dedup (`check-ref`) | p50: **{r['check_ref_ms']['p50']} ms**, p95: **{r['check_ref_ms']['p95']} ms** |\n"
        f"| Full Repository Lint | **{r['full_lint_s']} s** |\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run markdown-wiki-tools scale benchmark.")
    parser.add_argument("--articles", type=int, default=2000, help="Number of synthetic Markdown articles.")
    parser.add_argument("--output-json", help="Optional JSON output path.")
    parser.add_argument("--output-md", help="Optional Markdown output path.")
    args = parser.parse_args()

    report = run_benchmark(args.articles)
    md = render_markdown(report)
    if args.output_json:
        p = Path(args.output_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.output_md:
        p = Path(args.output_md)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
