from __future__ import annotations

from .cli import main
from .frontmatter import (
    build_markdown_document,
    coerce_tags,
    normalize_text,
    parse_markdown_file,
    parse_markdown_text,
    slugify,
    split_markdown_document,
)
from .index import DEFAULT_SKIP_DIRS, load_articles
from .lint import lint_articles
from .models import ArticleRecord, LintIssue, ReferenceEntry
from .refs import (
    canonicalize_url,
    check_reference,
    extract_pmcid,
    extract_pmid,
    extract_references,
    normalize_doi,
)
from .search import (
    DEFAULT_STOPWORDS,
    SEARCH_FIELD_WEIGHTS,
    match_candidates,
    search_articles,
)
from .tags import audit_tags, collect_tags, suggest_tags

__all__ = [
    "ArticleRecord",
    "DEFAULT_SKIP_DIRS",
    "DEFAULT_STOPWORDS",
    "LintIssue",
    "ReferenceEntry",
    "SEARCH_FIELD_WEIGHTS",
    "audit_tags",
    "build_markdown_document",
    "canonicalize_url",
    "check_reference",
    "coerce_tags",
    "collect_tags",
    "extract_pmcid",
    "extract_pmid",
    "extract_references",
    "lint_articles",
    "load_articles",
    "main",
    "match_candidates",
    "normalize_doi",
    "normalize_text",
    "parse_markdown_file",
    "parse_markdown_text",
    "search_articles",
    "slugify",
    "split_markdown_document",
    "suggest_tags",
]
