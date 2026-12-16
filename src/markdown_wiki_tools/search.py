"""Weighted full-text search and entity/topic candidate matching across wiki articles."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from .frontmatter import normalize_text
from .models import ArticleRecord

SEARCH_FIELD_WEIGHTS: dict[str, int] = {
    "title": 10,
    "tags": 7,
    "path": 5,
    "body": 2,
}

DEFAULT_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
        "between", "among", "after", "before", "during", "through", "about", "using",
        "based", "effect", "effects", "study", "studies", "trial", "trials", "review",
        "meta", "analysis", "systematic", "randomized", "randomised", "controlled",
        "clinical", "human", "humans", "patients", "adults", "mice", "rats", "animal",
        "animals", "cells", "vitro", "vivo", "model", "models", "extract", "extracts",
        "supplementation", "supplement", "treatment", "therapy", "health", "disease",
        "induced", "mediated", "associated", "evaluation", "assessment", "potential",
        "role", "mechanism", "mechanisms", "activity", "properties", "levels", "risk",
        "intake", "dietary", "oral", "daily", "acute", "chronic", "double", "blind",
        "placebo", "pilot", "cohort", "observational", "prospective", "retrospective",
    }
)


def _tokenize(text: str, *, min_len: int = 2) -> list[str]:
    return [tok for tok in normalize_text(text).split() if len(tok) >= min_len]


def _field_text(article: ArticleRecord, field_name: str) -> str:
    if field_name == "title":
        return normalize_text(article.title)
    if field_name == "tags":
        return normalize_text(" ".join(article.tags))
    if field_name == "path":
        return normalize_text(article.path)
    if field_name == "body":
        return normalize_text(article.body)
    return ""


def search_articles(
    articles: Sequence[ArticleRecord],
    query: str,
    *,
    match_mode: str = "all",
    fields: Sequence[str] | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search articles using 'all', 'any', or 'phrase' matching with weighted fields."""
    if match_mode not in {"all", "any", "phrase"}:
        raise ValueError(f"Invalid match_mode {match_mode!r}; expected all, any, or phrase")

    active_fields = tuple(fields) if fields else tuple(SEARCH_FIELD_WEIGHTS.keys())
    for f in active_fields:
        if f not in SEARCH_FIELD_WEIGHTS:
            raise ValueError(f"Unknown search field {f!r}")

    norm_query = normalize_text(query)
    if not norm_query:
        return []
    tokens = [t for t in norm_query.split() if t]

    hits: list[dict[str, Any]] = []
    for article in articles:
        field_texts = {f: _field_text(article, f) for f in active_fields}
        combined_text = " ".join(field_texts.values())

        if match_mode == "phrase":
            if norm_query not in combined_text:
                continue
            score = 0
            matched_fields: list[str] = []
            for f, text in field_texts.items():
                if norm_query in text:
                    score += SEARCH_FIELD_WEIGHTS[f] * 3
                    matched_fields.append(f)
        else:
            if match_mode == "all" and not all(tok in combined_text for tok in tokens):
                continue
            if match_mode == "any" and not any(tok in combined_text for tok in tokens):
                continue
            score = 0
            matched_fields = []
            for f, text in field_texts.items():
                field_tokens = set(text.split())
                exact_hits = sum(1 for tok in tokens if tok in field_tokens)
                substr_hits = sum(1 for tok in tokens if tok not in field_tokens and tok in text)
                if exact_hits or substr_hits:
                    matched_fields.append(f)
                    score += (exact_hits * SEARCH_FIELD_WEIGHTS[f] * 2) + (
                        substr_hits * SEARCH_FIELD_WEIGHTS[f]
                    )
            if norm_query in field_texts.get("title", ""):
                score += 25

        if score > 0:
            hits.append(
                {
                    **article.to_summary_dict(),
                    "score": score,
                    "matched_fields": matched_fields,
                }
            )

    hits.sort(key=lambda item: (-item["score"], item["title"].lower(), item["path"]))
    return hits[: max(1, limit)]


def match_candidates(
    articles: Sequence[ArticleRecord],
    *,
    title: str = "",
    text: str = "",
    hint: str = "",
    stopwords: frozenset[str] = DEFAULT_STOPWORDS,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Rank existing wiki articles that match the entity/topic of an incoming document."""
    norm_title = normalize_text(title)
    norm_hint = normalize_text(hint)
    norm_text = normalize_text(text)

    source_tokens = {
        tok
        for tok in (_tokenize(title, min_len=3) + _tokenize(hint, min_len=3) + _tokenize(text[:2500], min_len=3))
        if tok not in stopwords
    }
    title_tokens = {tok for tok in _tokenize(title, min_len=3) if tok not in stopwords}
    hint_tokens = {tok for tok in _tokenize(hint, min_len=3) if tok not in stopwords}

    ranked: list[dict[str, Any]] = []
    for article in articles:
        art_title_norm = normalize_text(article.title)
        art_stem_norm = normalize_text(article.stem)
        art_title_tokens = [t for t in _tokenize(article.title, min_len=3) if t not in stopwords]
        if not art_title_tokens and not art_title_norm:
            continue

        score = 0
        reasons: list[str] = []

        # Strongest signal: article title/entity phrase appears verbatim in incoming title or hint
        entity_re = re.compile(rf"(?<!\w){re.escape(art_title_norm)}(?!\w)") if len(art_title_norm) >= 3 else None
        if entity_re is not None:
            if norm_hint and entity_re.search(norm_hint):
                score += 100
                reasons.append("exact_entity_in_hint")
            if norm_title and entity_re.search(norm_title):
                score += 90
                reasons.append("exact_entity_in_title")
            elif len(art_title_norm) >= 5 and " " not in art_title_norm and "nano" + art_title_norm in title_tokens:
                # A named nanoformulation can suggest its parent page without
                # claiming that their preparations or effects are equivalent.
                score += 60
                reasons.append("nanoformulation_in_title")
            elif norm_text and entity_re.search(norm_text[:6000]):
                score += 45
                reasons.append("exact_entity_in_text")

        # Token overlap with article title (requires full coverage for multi-word titles to avoid false partial matches)
        if art_title_tokens:
            title_overlap = [t for t in art_title_tokens if t in title_tokens or t in hint_tokens]
            if len(title_overlap) == len(art_title_tokens):
                score += 55
                reasons.append(f"full_title_tokens:{','.join(title_overlap)}")
            elif len(art_title_tokens) > 1 and len(title_overlap) >= 1:
                ratio = len(title_overlap) / len(art_title_tokens)
                if ratio >= 0.5:
                    score += int(30 * ratio)
                    reasons.append(f"partial_title_tokens:{','.join(title_overlap)}")

        # Tag overlap (secondary signal)
        art_tag_tokens = {
            tok
            for tag in article.tags
            for tok in _tokenize(tag, min_len=4)
            if tok not in stopwords
        }
        shared_tags = sorted(art_tag_tokens & source_tokens)
        if shared_tags and score > 0:
            score += min(20, len(shared_tags) * 5)
            reasons.append(f"tags:{','.join(shared_tags[:4])}")
        elif art_stem_norm and art_stem_norm == norm_hint:
            score += 95
            reasons.append("exact_stem_match")

        if score > 0:
            ranked.append(
                {
                    **article.to_summary_dict(),
                    "score": score,
                    "reasons": reasons,
                }
            )

    ranked.sort(key=lambda item: (-item["score"], item["title"].lower(), item["path"]))
    return ranked[: max(1, limit)]
