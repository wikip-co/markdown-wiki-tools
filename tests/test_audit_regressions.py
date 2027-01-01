from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from markdown_wiki_tools import (
    ArticleRecord,
    check_reference,
    extract_pmid,
    extract_references,
    lint_articles,
    load_articles,
    normalize_doi,
    parse_markdown_text,
)
from markdown_wiki_tools.index import CACHE_SCHEMA_VERSION


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://doi.org/10.1016/S0378-8741(02)00147-2", "10.1016/S0378-8741(02)00147-2"),
        ("http://dx.doi.org/10.1016/S0367-326X(02)00304-0", "10.1016/S0367-326X(02)00304-0"),
        ("doi:10.1093/advances/nmz013", "10.1093/advances/nmz013"),
        ("DOI: 10.1000/test.1.", "10.1000/test.1"),
        ("(10.1016/S0378-8741(02)00147-2).", "10.1016/S0378-8741(02)00147-2"),
        ("10.1002/(SICI)1097-0142(1999)", "10.1002/(SICI)1097-0142(1999)"),
        ("https://example.org/doi/10.1000/abc/full", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc/abstract", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc/pdf", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc/epdf", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc/html", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc.pdf", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc.full", "10.1000/abc"),
        ("https://example.org/doi/10.1000/abc.full.pdf", "10.1000/abc"),
        (
            "https://link.springer.com/article/10.1007/s00394-024-03456-7/tables/1",
            "10.1007/s00394-024-03456-7",
        ),
        (
            "https://link.springer.com/article/10.1007/s00394-024-03456-7/figures/2?utm_source=x",
            "10.1007/s00394-024-03456-7",
        ),
    ],
)
def test_normalize_doi_canonical_cases(raw: str, expected: str) -> None:
    assert normalize_doi(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("34567890", "34567890"),
        ("https://pubmed.ncbi.nlm.nih.gov/34567890?utm_source=scholar", "34567890"),
        ("https://pubmed.ncbi.nlm.nih.gov/34567890/?utm_source=scholar", "34567890"),
        ("https://pubmed.ncbi.nlm.nih.gov/34567890#abstract", "34567890"),
        ("PMID: 34567890", "34567890"),
        ("PMID 34567890", "34567890"),
    ],
)
def test_extract_pmid_handles_query_strings_and_bare_pmids(raw: str, expected: str) -> None:
    assert extract_pmid(raw) == expected


def test_extract_and_check_ref_parenthesized_links_bare_ids_and_springer_tables() -> None:
    body = (
        "## Healing Properties\n\n"
        "- Cistanche reduced pain.[^1]\n"
        "- Zinc supported immunity.[^2]\n"
        "- Acemannan enhanced lymphocytes.[^3]\n"
        "- PubMed query and bare PMID.[^4]\n"
        "- Springer table link.[^5]\n\n"
        "```markdown\n"
        "Example only: doi:10.1000/inside-code-block PMID: 99999999\n"
        "```\n\n"
        "[^1]: **Link:** [https://doi.org/10.1016/S0378-8741(02)00147-2](https://doi.org/10.1016/S0378-8741(02)00147-2)\n"
        "[^2]: Read et al. (2019). Advances in Nutrition. doi:10.1093/advances/nmz013\n"
        "[^3]: **Title:** [Enhancement by acemannan (CarrisynTM)](https://doi.org/10.1016/0192-0561(88)90043-4)\n"
        "[^4]: [PubMed](https://pubmed.ncbi.nlm.nih.gov/34567890?utm_source=alert) and PMID: 87654321\n"
        "[^5]: [Table](https://link.springer.com/article/10.1007/s00394-024-03456-7/tables/1)\n"
    )
    article = ArticleRecord(
        path="Natural Healing/Sample.md",
        title="Sample",
        stem="Sample",
        tags=["Test"],
        permalink=None,
        body=body,
    )

    refs = extract_references(article)
    assert all(r.doi != "10.1000/inside-code-block" for r in refs)
    assert all(r.pmid != "99999999" for r in refs)

    assert check_reference([article], "10.1016/S0378-8741(02)00147-2")["exists"] is True
    assert check_reference([article], "10.1093/advances/nmz013")["exists"] is True
    assert check_reference([article], "10.1016/0192-0561(88)90043-4")["exists"] is True
    assert check_reference([article], "34567890")["exists"] is True
    assert check_reference([article], "PMID: 87654321")["exists"] is True
    assert check_reference([article], "10.1007/s00394-024-03456-7")["exists"] is True


def test_frontmatter_bom_trailing_whitespace_unclosed_and_date_consistency(tmp_path: Path) -> None:
    bom_doc = "\ufeff---   \ntitle: Bommed\ndate: 2026-05-01\ntags:\n- Herb\n---  \n\nBody text.\n"
    meta, body, err = parse_markdown_text(bom_doc)
    assert err is None
    assert meta["title"] == "Bommed"
    assert meta["date"] == "2026-05-01"
    assert isinstance(meta["date"], str)
    assert "Body text." in body

    unclosed = "---\ntitle: Unclosed\ntags:\n- A\n\nForgot closing delimiter.\n"
    meta2, _, err2 = parse_markdown_text(unclosed)
    assert meta2 == {}
    assert err2 == "unclosed frontmatter"

    # Uncached and SQLite-cached loads return identical date scalar types
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "DatePage.md").write_text(bom_doc, encoding="utf-8")
    cache = tmp_path / "index.db"

    uncached = load_articles(wiki)
    cached_miss = load_articles(wiki, cache_db=cache)
    cached_hit = load_articles(wiki, cache_db=cache)
    assert uncached[0].metadata == cached_miss[0].metadata == cached_hit[0].metadata


def test_sqlite_cache_schema_version_rebuilds_stale_db(tmp_path: Path) -> None:
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "Page.md").write_text("---\ntitle: Fresh Title\ntags:\n- Herb\n---\n\nBody.\n", encoding="utf-8")
    cache = tmp_path / "stale.db"

    # Seed an old schema v0 cache with stale title
    conn = sqlite3.connect(str(cache))
    try:
        conn.execute("PRAGMA user_version = 0")
        conn.execute(
            """
            CREATE TABLE article_cache (
                repo_root TEXT NOT NULL,
                rel_path TEXT NOT NULL,
                mtime_ns INTEGER NOT NULL,
                size INTEGER NOT NULL,
                title TEXT NOT NULL,
                stem TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                permalink TEXT,
                body TEXT NOT NULL,
                frontmatter_error TEXT,
                metadata_json TEXT NOT NULL,
                PRIMARY KEY (repo_root, rel_path)
            )
            """
        )
        stat = (wiki / "Page.md").stat()
        conn.execute(
            "INSERT INTO article_cache VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(wiki.resolve()),
                "Page.md",
                stat.st_mtime_ns,
                stat.st_size,
                "Stale Cached Title",
                "Page",
                '["Herb"]',
                None,
                "Stale body",
                None,
                '{"title": "Stale Cached Title"}',
            ),
        )
        conn.commit()
    finally:
        conn.close()

    rebuilt = load_articles(wiki, cache_db=cache)
    assert len(rebuilt) == 1
    assert rebuilt[0].title == "Fresh Title"

    conn = sqlite3.connect(str(cache))
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == CACHE_SCHEMA_VERSION
    finally:
        conn.close()


def test_lint_skips_fenced_code_blocks() -> None:
    body = (
        "## Overview\n\n"
        "- Valid claim.[^1]\n\n"
        "```markdown\n"
        "Example footnote ref[^99] and unused def:\n"
        "[^88]: Inside code block\n"
        "```\n\n"
        "~~~text\n"
        "Another ref[^77]\n"
        "~~~\n\n"
        "[^1]: Real footnote.\n"
    )
    art = ArticleRecord(
        path="Test/Fenced.md",
        title="Fenced",
        stem="Fenced",
        tags=["Test"],
        permalink=None,
        body=body,
        metadata={"title": "Fenced", "tags": ["Test"]},
    )
    report = lint_articles([art])
    assert report["issue_count"] == 0
