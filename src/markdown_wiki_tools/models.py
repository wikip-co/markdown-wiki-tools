from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ArticleRecord:
    path: str
    title: str
    stem: str
    tags: list[str]
    permalink: str | None
    body: str
    frontmatter_error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def route_key(self) -> str:
        if self.permalink:
            return self.permalink.strip("/")
        return self.stem

    @property
    def top_domain(self) -> str:
        parts = self.path.split("/", 1)
        return parts[0] if len(parts) > 1 else ""

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "title": self.title,
            "stem": self.stem,
            "tags": list(self.tags),
            "permalink": self.permalink,
            "route_key": self.route_key,
            "top_domain": self.top_domain,
        }


@dataclass(frozen=True, slots=True)
class ReferenceEntry:
    path: str
    article_title: str
    ref_num: str
    url: str
    canonical_url: str
    doi: str
    pmid: str
    pmcid: str
    title: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class LintIssue:
    path: str
    issues: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
