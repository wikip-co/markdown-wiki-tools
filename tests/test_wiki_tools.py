from __future__ import annotations

import json
from pathlib import Path

from markdown_wiki_tools import (
    audit_tags,
    build_markdown_document,
    check_reference,
    lint_articles,
    load_articles,
    match_candidates,
    parse_markdown_text,
    search_articles,
    suggest_tags,
)
from markdown_wiki_tools.cli import main
from markdown_wiki_tools.tags import collect_tags


def _make_wiki(root: Path) -> Path:
    (root / "Natural Healing").mkdir(parents=True)
    (root / "Science").mkdir(parents=True)

    (root / "Natural Healing" / "Turmeric.md").write_text(
        build_markdown_document(
            {"title": "Turmeric", "tags": ["Anti-Inflammatory", "Antioxidant", "Curcuminoids"]},
            (
                "**Turmeric** (Curcuma longa) is a rhizomatous herb.\n\n"
                "## Healing Properties\n\n"
                "### Anti-Inflammatory\n\n"
                "- Curcumin reduced CRP in adults.[^1]\n\n"
                "[^1]: **Title:** [Curcumin Clinical Trial](https://doi.org/10.1000/curc.1)\n"
                "**PubMed:** https://pubmed.ncbi.nlm.nih.gov/34567890/\n"
            ),
        ),
        encoding="utf-8",
    )
    (root / "Natural Healing" / "Ginger.md").write_text(
        build_markdown_document(
            {"title": "Ginger", "tags": ["anti inflammatory", "Nausea Relief"]},
            (
                "**Ginger** (Zingiber officinale) supports digestion.\n\n"
                "## Healing Properties\n\n"
                "- Reduced nausea in clinical trials.[^1]\n\n"
                "[^1]: [PMC Paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC9876543/?utm_source=scholar)\n"
            ),
        ),
        encoding="utf-8",
    )
    (root / "Science" / "Broken.md").write_text(
        "---\ntitle: Broken Page\ntags:\n- Alpha\n- alpha\n---\n\nClaim with dangling footnote.[^2]\n\n[^1]: Unused footnote.\n",
        encoding="utf-8",
    )
    return root


def test_frontmatter_round_trip() -> None:
    meta = {"title": "Berberine", "tags": ["Glycemic Control", "Lipids"]}
    doc = build_markdown_document(meta, "## Overview\n\nHello.\n")
    parsed_meta, body, err = parse_markdown_text(doc)
    assert err is None
    assert parsed_meta == meta
    assert "## Overview" in body


def test_incremental_sqlite_cache_updates_on_modification_and_deletion(tmp_path: Path) -> None:
    wiki = _make_wiki(tmp_path / "wiki")
    cache = tmp_path / "cache.db"

    first = load_articles(wiki, cache_db=cache)
    assert len(first) == 3

    # Warm load uses cache
    warm = load_articles(wiki, cache_db=cache)
    assert len(warm) == 3

    # Modify a file -> cache picks up updated content
    ginger = wiki / "Natural Healing" / "Ginger.md"
    ginger.write_text(
        build_markdown_document({"title": "Ginger Root", "tags": ["Digestive"]}, "Updated body text."),
        encoding="utf-8",
    )
    (wiki / "Science" / "Broken.md").unlink()
    refreshed = load_articles(wiki, cache_db=cache)
    assert len(refreshed) == 2
    assert any(a.title == "Ginger Root" for a in refreshed)


def test_search_modes_and_entity_matching(tmp_path: Path) -> None:
    wiki = _make_wiki(tmp_path / "wiki")
    articles = load_articles(wiki, domain="Natural Healing")

    phrase_hits = search_articles(articles, "nausea relief", match_mode="phrase")
    assert [h["title"] for h in phrase_hits] == ["Ginger"]

    all_hits = search_articles(articles, "turmeric antioxidant", match_mode="all")
    assert [h["title"] for h in all_hits] == ["Turmeric"]

    title_only = search_articles(articles, "curcuminoids", fields=["title"])
    assert title_only == []

    matched = match_candidates(
        articles,
        title="Effects of Turmeric Extract on Inflammation in Adults",
        hint="Turmeric",
    )
    assert matched[0]["title"] == "Turmeric"
    assert matched[0]["score"] >= 150


def test_tags_audit_and_suggestions(tmp_path: Path) -> None:
    wiki = _make_wiki(tmp_path / "wiki")
    articles = load_articles(wiki)

    audit = audit_tags(articles)
    assert audit["group_count"] == 2
    by_norm = {g["normalized"]: g for g in audit["groups"]}
    assert set(by_norm) == {"anti inflammatory", "alpha"}
    assert len(by_norm["anti inflammatory"]["variants"]) == 2

    suggestions = suggest_tags(collect_tags(articles), "anti inflam")
    assert suggestions
    assert "inflammatory" in suggestions[0]["tag"].lower()


def test_lint_catches_duplicate_tags_and_footnote_mismatches(tmp_path: Path) -> None:
    wiki = _make_wiki(tmp_path / "wiki")
    articles = load_articles(wiki)
    report = lint_articles(articles)

    assert report["scanned_files"] == 3
    assert report["issue_count"] == 1
    broken = report["files"][0]
    assert broken["path"] == "Science/Broken.md"
    assert any(i.startswith("duplicate_tags:") for i in broken["issues"])
    assert "undefined_footnotes:2" in broken["issues"]
    assert "unused_footnotes:1" in broken["issues"]


def test_check_ref_matches_doi_pmid_pmc_and_canonical_url(tmp_path: Path) -> None:
    wiki = _make_wiki(tmp_path / "wiki")
    articles = load_articles(wiki)

    doi_hit = check_reference(articles, "10.1000/curc.1")
    assert doi_hit["exists"] is True
    assert doi_hit["hits"][0]["matched_by"] == "doi"
    assert doi_hit["hits"][0]["ref_num"] == "1"

    pmid_hit = check_reference(articles, "34567890")
    assert pmid_hit["exists"] is True
    assert pmid_hit["hits"][0]["matched_by"] == "pmid"

    pmc_hit = check_reference(articles, "PMC9876543")
    assert pmc_hit["exists"] is True
    assert pmc_hit["hits"][0]["matched_by"] == "pmcid"

    url_hit = check_reference(articles, "https://pmc.ncbi.nlm.nih.gov/articles/PMC9876543")
    assert url_hit["exists"] is True


def test_cli_end_to_end_json(tmp_path: Path, capsys) -> None:
    wiki = _make_wiki(tmp_path / "wiki")

    assert main(["search", "turmeric", "--repo", str(wiki), "--compact"]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["count"] == 1

    assert main(["check-ref", "10.1000/curc.1", "--repo", str(wiki), "--compact"]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["exists"] is True

    assert main(["lint", "--repo", str(wiki), "--fail-on-issues", "--compact"]) == 1
    lint_out = json.loads(capsys.readouterr().out)
    assert lint_out["ok"] is False
    assert lint_out["result"]["issue_count"] == 1


def test_formulation_match_requires_complete_named_token(tmp_path: Path) -> None:
    articles = load_articles(_make_wiki(tmp_path), domain="Natural Healing")
    hits = match_candidates(articles, title="A trial of nanoginger")
    assert hits[0]["title"] == "Ginger"
    assert "nanoformulation_in_title" in hits[0]["reasons"]
    assert not match_candidates(articles, title="A trial of nanogingerol")
