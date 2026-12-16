"""Citation extraction and URL/DOI/PMID/PMC duplicate lookup across Markdown wikis."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from .frontmatter import normalize_text
from .models import ArticleRecord, ReferenceEntry

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
PMID_RE = re.compile(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d{5,9})(?:/|$)", re.IGNORECASE)
PMC_RE = re.compile(r"\b(PMC\d{5,10})\b", re.IGNORECASE)
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
BARE_URL_RE = re.compile(r"(?<!\()https?://[^\s<>)\"']+")
FOOTNOTE_START_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.*)$")

TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "via"})


def normalize_doi(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = unquote(raw.strip())
    cleaned = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE)
    # OUP appends a numeric page ID after the DOI on article and PDF URLs.
    # Numeric components can be legitimate in bare DOIs and on other hosts.
    if re.match(r"^https?://academic\.oup\.com/", cleaned, re.IGNORECASE):
        path = urlsplit(cleaned).path
        oup = re.search(
            r"/(?:advance-)?article(?:-abstract|-pdf)?/doi/(10\.1093/[^/]+/[^/]+)/[0-9]+(?:/[^/]+\.pdf)?/?$",
            path, re.IGNORECASE,
        )
        if oup:
            cleaned = oup.group(1)
    match = DOI_RE.search(cleaned)
    return match.group(1).rstrip(".,;)]}") if match else ""


def extract_pmid(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.strip()
    if text.isdigit() and 5 <= len(text) <= 9:
        return text
    match = PMID_RE.search(text)
    return match.group(1) if match else ""


def extract_pmcid(raw: str | None) -> str:
    if not raw:
        return ""
    match = PMC_RE.search(raw)
    return match.group(1).upper() if match else ""


def canonicalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw.startswith(("http://", "https://")):
        return ""
    parsed = urlsplit(raw)
    if not parsed.hostname:
        return ""
    host = parsed.hostname.lower().removeprefix("www.")
    path = re.sub(r"/{2,}", "/", parsed.path or "/").rstrip("/") or "/"
    kept = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    kept.sort()
    return urlunsplit(("https", host, path, urlencode(kept), ""))


def extract_references(article: ArticleRecord) -> list[ReferenceEntry]:
    """Extract all URLs/DOIs/PMIDs/PMCs from footnotes and body links in an article."""
    entries: list[ReferenceEntry] = []
    seen: set[tuple[str, str]] = set()
    current_fn = ""

    for line in article.body.splitlines():
        fn_match = FOOTNOTE_START_RE.match(line)
        if fn_match:
            current_fn = fn_match.group(1).strip()
        elif line.strip() == "":
            current_fn = ""

        # Markdown links [title](url)
        for link_title, raw_url in MD_LINK_RE.findall(line):
            url = raw_url.rstrip(".,;)")
            key = (current_fn, url)
            if key in seen:
                continue
            seen.add(key)
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    doi=normalize_doi(url) or normalize_doi(line),
                    pmid=extract_pmid(url),
                    pmcid=extract_pmcid(url),
                    title=link_title.strip(),
                )
            )

        # Bare URLs not inside Markdown link syntax
        stripped_md = MD_LINK_RE.sub(" ", line)
        for raw_url in BARE_URL_RE.findall(stripped_md):
            url = raw_url.rstrip(".,;)")
            key = (current_fn, url)
            if key in seen:
                continue
            seen.add(key)
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    doi=normalize_doi(url),
                    pmid=extract_pmid(url),
                    pmcid=extract_pmcid(url),
                    title="",
                )
            )

    return entries


def check_reference(
    articles: Sequence[ArticleRecord],
    identifier: str,
    *,
    limit: int = 20,
) -> dict[str, Any]:
    """Check if a URL, DOI, PMID, PMC ID, or title is already cited across the wiki."""
    raw = (identifier or "").strip()
    if not raw:
        return {"identifier": raw, "exists": False, "hit_count": 0, "hits": []}

    target_url = canonicalize_url(raw)
    target_doi = normalize_doi(raw).lower()
    target_pmid = extract_pmid(raw)
    target_pmcid = extract_pmcid(raw)
    target_title = normalize_text(raw) if not (target_url or target_doi or target_pmid or target_pmcid) else ""

    hits: list[dict[str, Any]] = []
    for article in articles:
        for ref in extract_references(article):
            matched_by = ""
            if target_doi and ref.doi.lower() == target_doi:
                matched_by = "doi"
            elif target_pmid and ref.pmid == target_pmid:
                matched_by = "pmid"
            elif target_pmcid and ref.pmcid == target_pmcid:
                matched_by = "pmcid"
            elif target_url and ref.canonical_url == target_url:
                matched_by = "url"
            elif target_title and len(target_title) >= 8 and normalize_text(ref.title) == target_title:
                matched_by = "title"

            if matched_by:
                item = ref.to_dict()
                item["matched_by"] = matched_by
                hits.append(item)

    return {
        "identifier": raw,
        "exists": bool(hits),
        "hit_count": len(hits),
        "hits": hits[: max(1, limit)],
    }
