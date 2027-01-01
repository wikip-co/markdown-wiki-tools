"""YAML frontmatter parsing, normalization, and round-trip Markdown rendering."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml


def _normalize_yaml_value(value: Any) -> Any:
    """Convert YAML date/datetime scalars to ISO strings so cached and uncached metadata match."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _normalize_yaml_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_yaml_value(item) for item in value]
    return value


def normalize_text(text: str) -> str:
    ascii_text = (
        unicodedata.normalize("NFKD", text or "")
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def slugify(text: str) -> str:
    return re.sub(r"-{2,}", "-", normalize_text(text).replace(" ", "-")).strip("-")


def split_markdown_document(text: str) -> tuple[str | None, str]:
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n")
    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, normalized
    end_index: int | None = None
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_index = idx
            break
    if end_index is None:
        return None, normalized
    return "\n".join(lines[1:end_index]), "\n".join(lines[end_index + 1 :])


def parse_markdown_text(text: str) -> tuple[dict[str, Any], str, str | None]:
    """Parse YAML frontmatter and body from Markdown text.

    Returns (metadata, body, frontmatter_error).
    """
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n")
    lines = normalized.splitlines()
    fm_text, body = split_markdown_document(normalized)
    if fm_text is None:
        if lines and lines[0].strip() == "---":
            return {}, body, "unclosed frontmatter"
        return {}, body, None
    try:
        parsed = yaml.safe_load(fm_text)
    except yaml.YAMLError as exc:
        return {}, body, str(exc)
    if parsed is None:
        return {}, body, None
    if not isinstance(parsed, dict):
        return {}, body, "frontmatter is not a YAML mapping"
    return _normalize_yaml_value(parsed), body, None


def parse_markdown_file(path: str | Path) -> tuple[dict[str, Any], str, str | None]:
    text = Path(path).expanduser().read_text(encoding="utf-8", errors="replace")
    return parse_markdown_text(text)


def coerce_tags(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        stripped = value.strip()
        return [stripped] if stripped else []
    return []


def build_markdown_document(metadata: dict[str, Any], body: str) -> str:
    cleaned = {
        str(k): v
        for k, v in metadata.items()
        if v not in (None, "", [])
    }
    normalized_body = body.lstrip("\n")
    if not cleaned:
        return normalized_body
    frontmatter = yaml.safe_dump(
        cleaned,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    ).strip()
    if normalized_body:
        return f"---\n{frontmatter}\n---\n\n{normalized_body}"
    return f"---\n{frontmatter}\n---\n"
