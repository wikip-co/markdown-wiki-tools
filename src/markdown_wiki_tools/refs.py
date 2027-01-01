"""Citation extraction and URL/DOI/PMID/PMC duplicate lookup across Markdown wikis."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from .frontmatter import normalize_text
from .models import ArticleRecord, ReferenceEntry

DOI_RE = re.compile(r"(?<![A-Za-z0-9])(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")
PMID_RE = re.compile(
    r"(?:pubmed\.ncbi\.nlm\.nih\.gov|ncbi\.nlm\.nih\.gov/pubmed)/(\d{5,9})(?:[/?#]|$)",
    re.IGNORECASE,
)
BARE_PMID_RE = re.compile(r"\bPMID(?:\s*[:#]\s*|\s+)(\d{5,9})\b", re.IGNORECASE)
PMC_RE = re.compile(r"\b(PMC\d{5,10})\b", re.IGNORECASE)
MD_LINK_START_RE = re.compile(r"\[([^\]]*)\]\(")
BARE_URL_RE = re.compile(r"https?://[^\s<>\"']+")
FOOTNOTE_START_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.*)$")
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_DOI_TRAILING_SUFFIX_RE = re.compile(
    r"(?:/tables/\d+|/figures/\d+|/(?:full|abstract|pdf|epdf|html)|\.(?:pdf|full))$",
    re.IGNORECASE,
)

TRACKING_PARAMS = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "via"})


def _strip_trailing_balanced(token: str, *, trailing_chars: str = ".,;:/]}") -> str:
    """Strip trailing sentence punctuation and unmatched closing parentheses."""
    value = token
    while value:
        if value[-1] in trailing_chars or (
            value[-1] == ")" and value.count(")") > value.count("(")
        ):
            value = value[:-1]
        else:
            break
    return value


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
            path,
            re.IGNORECASE,
        )
        if oup:
            cleaned = oup.group(1)
    match = DOI_RE.search(cleaned)
    if not match:
        return ""
    doi = _strip_trailing_balanced(match.group(1))
    while True:
        stripped = _DOI_TRAILING_SUFFIX_RE.sub("", doi)
        stripped = _strip_trailing_balanced(stripped)
        if stripped == doi:
            break
        doi = stripped
    return doi


def extract_pmid(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.strip()
    if text.isdigit() and 5 <= len(text) <= 9:
        return text
    match = PMID_RE.search(text)
    if match:
        return match.group(1)
    bare = BARE_PMID_RE.search(text)
    return bare.group(1) if bare else ""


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


def _extract_markdown_links(line: str) -> tuple[list[tuple[str, str]], str]:
    """Extract [title](https://...) links supporting balanced parentheses inside URLs."""
    links: list[tuple[str, str]] = []
    out_chunks: list[str] = []
    cursor = 0
    length = len(line)

    while cursor < length:
        match = MD_LINK_START_RE.search(line, cursor)
        if not match:
            out_chunks.append(line[cursor:])
            break

        title = match.group(1)
        url_start = match.end()
        pos = url_start

        # Support optional angle-bracketed URLs: [title](<https://...>)
        if pos < length and line[pos] == "<":
            close_angle = line.find(">", pos + 1)
            if close_angle != -1 and close_angle + 1 < length and line[close_angle + 1] == ")":
                candidate = line[pos + 1 : close_angle].strip()
                if candidate.lower().startswith(("http://", "https://")):
                    links.append((title, candidate))
                    out_chunks.append(line[cursor : match.start()])
                    out_chunks.append(" ")
                    cursor = close_angle + 2
                    continue

        if not line[pos:].lower().startswith(("http://", "https://")):
            out_chunks.append(line[cursor : match.end()])
            cursor = match.end()
            continue

        depth = 1
        while pos < length and depth > 0:
            ch = line[pos]
            if ch in " \t\r\n<>":
                break
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            pos += 1

        if depth == 0:
            raw_url = line[url_start:pos]
            links.append((title, raw_url))
            out_chunks.append(line[cursor : match.start()])
            out_chunks.append(" ")
            cursor = pos + 1
        else:
            out_chunks.append(line[cursor : match.end()])
            cursor = match.end()

    return links, "".join(out_chunks)


def _extract_bare_urls(text: str) -> tuple[list[str], str]:
    """Extract bare http(s):// URLs preserving balanced parentheses, returning (urls, remainder)."""
    urls: list[str] = []
    out_chunks: list[str] = []
    cursor = 0

    for match in BARE_URL_RE.finditer(text):
        raw = match.group(0)
        cleaned = _strip_trailing_balanced(raw, trailing_chars=".,;:]}")
        urls.append(cleaned)
        out_chunks.append(text[cursor : match.start()])
        out_chunks.append(" ")
        # Preserve any stripped trailing text in remainder (usually punctuation/closing paren)
        cursor = match.start() + len(cleaned)

    out_chunks.append(text[cursor:])
    return urls, "".join(out_chunks)


def extract_references(article: ArticleRecord) -> list[ReferenceEntry]:
    """Extract all URLs/DOIs/PMIDs/PMCs from footnotes and body links in an article."""
    entries: list[ReferenceEntry] = []
    seen_urls: set[tuple[str, str]] = set()
    seen_dois: set[tuple[str, str]] = set()
    seen_pmids: set[tuple[str, str]] = set()
    seen_pmcids: set[tuple[str, str]] = set()
    current_fn = ""
    fence_char = ""
    fence_len = 0

    for line in article.body.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not fence_char:
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and line.strip() == marker:
                fence_char = ""
                fence_len = 0
                continue
        if fence_char:
            continue

        fn_match = FOOTNOTE_START_RE.match(line)
        if fn_match:
            current_fn = fn_match.group(1).strip()
        elif line.strip() == "":
            current_fn = ""

        # 1. Markdown links [title](url) with balanced parenthesis support
        md_links, stripped_md = _extract_markdown_links(line)
        for link_title, raw_url in md_links:
            url = _strip_trailing_balanced(raw_url, trailing_chars=".,;:]}")
            key = (current_fn, url)
            if key in seen_urls:
                continue
            seen_urls.add(key)
            doi = normalize_doi(url)
            pmid = extract_pmid(url)
            pmcid = extract_pmcid(url)
            if doi:
                seen_dois.add((current_fn, doi.lower()))
            if pmid:
                seen_pmids.add((current_fn, pmid))
            if pmcid:
                seen_pmcids.add((current_fn, pmcid))
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    doi=doi,
                    pmid=pmid,
                    pmcid=pmcid,
                    title=link_title.strip(),
                )
            )

        # 2. Bare URLs not inside Markdown link syntax
        bare_urls, non_url_text = _extract_bare_urls(stripped_md)
        for url in bare_urls:
            key = (current_fn, url)
            if key in seen_urls:
                continue
            seen_urls.add(key)
            doi = normalize_doi(url)
            pmid = extract_pmid(url)
            pmcid = extract_pmcid(url)
            if doi:
                seen_dois.add((current_fn, doi.lower()))
            if pmid:
                seen_pmids.add((current_fn, pmid))
            if pmcid:
                seen_pmcids.add((current_fn, pmcid))
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url=url,
                    canonical_url=canonicalize_url(url),
                    doi=doi,
                    pmid=pmid,
                    pmcid=pmcid,
                    title="",
                )
            )

        # 3. Bare DOIs, PMIDs, and PMCIDs outside http(s):// URLs
        for doi_match in DOI_RE.finditer(non_url_text):
            doi = normalize_doi(doi_match.group(1))
            if not doi:
                continue
            doi_key = (current_fn, doi.lower())
            if doi_key in seen_dois:
                continue
            seen_dois.add(doi_key)
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url="",
                    canonical_url="",
                    doi=doi,
                    pmid="",
                    pmcid="",
                    title="",
                )
            )

        for pmid_match in BARE_PMID_RE.finditer(non_url_text):
            pmid = pmid_match.group(1)
            pmid_key = (current_fn, pmid)
            if pmid_key in seen_pmids:
                continue
            seen_pmids.add(pmid_key)
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url="",
                    canonical_url="",
                    doi="",
                    pmid=pmid,
                    pmcid="",
                    title="",
                )
            )

        for pmc_match in PMC_RE.finditer(non_url_text):
            pmcid = pmc_match.group(1).upper()
            pmc_key = (current_fn, pmcid)
            if pmc_key in seen_pmcids:
                continue
            seen_pmcids.add(pmc_key)
            entries.append(
                ReferenceEntry(
                    path=article.path,
                    article_title=article.title,
                    ref_num=current_fn,
                    url="",
                    canonical_url="",
                    doi="",
                    pmid="",
                    pmcid=pmcid,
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
