"""Fast Markdown repository loader with optional incremental SQLite cache (zero cache leaks)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path

from .frontmatter import coerce_tags, parse_markdown_file
from .models import ArticleRecord

CACHE_SCHEMA_VERSION = 2

DEFAULT_SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".github",
        ".venv",
        "node_modules",
        "__pycache__",
        ".obsidian",
        ".trash",
        "dist",
        "build",
    }
)


def _article_from_file(repo_root: Path, md_path: Path) -> ArticleRecord:
    rel_path = md_path.relative_to(repo_root).as_posix()
    metadata, body, fm_error = parse_markdown_file(md_path)
    raw_title = metadata.get("title")
    title = str(raw_title).strip() if isinstance(raw_title, str) and raw_title.strip() else md_path.stem
    tags = coerce_tags(metadata.get("tags"))
    raw_permalink = metadata.get("permalink")
    permalink = str(raw_permalink).strip() if isinstance(raw_permalink, str) and raw_permalink.strip() else None
    return ArticleRecord(
        path=rel_path,
        title=title,
        stem=md_path.stem,
        tags=tags,
        permalink=permalink,
        body=body,
        frontmatter_error=fm_error,
        metadata=metadata,
    )


def _iter_markdown_files(
    repo_root: Path,
    *,
    domain: str | None = None,
    skip_dirs: frozenset[str] = DEFAULT_SKIP_DIRS,
) -> list[Path]:
    scan_root = repo_root
    if domain:
        cleaned = domain.strip().strip("/")
        candidate = (repo_root / cleaned).resolve()
        if repo_root not in candidate.parents and candidate != repo_root:
            raise ValueError(f"Domain escapes repository root: {domain!r}")
        if not candidate.is_dir():
            return []
        scan_root = candidate

    files: list[Path] = []
    for path in sorted(scan_root.rglob("*.md")):
        rel_parts = path.relative_to(repo_root).parts
        if any(part in skip_dirs or part.startswith(".") for part in rel_parts[:-1]):
            continue
        if path.is_file():
            files.append(path)
    return files


# @lat: [[lat.md/operation#Resolve a subject and citation]]
def load_articles(
    repo_root: str | Path,
    *,
    domain: str | None = None,
    cache_db: str | Path | None = None,
    skip_dirs: frozenset[str] = DEFAULT_SKIP_DIRS,
) -> list[ArticleRecord]:
    """Load Markdown articles from a repository, optionally using an incremental SQLite cache."""
    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Markdown repository directory not found: {root}")

    files = _iter_markdown_files(root, domain=domain, skip_dirs=skip_dirs)

    if cache_db is None:
        return [_article_from_file(root, p) for p in files]

    cache_path = Path(cache_db).expanduser().resolve()
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    with contextlib.closing(sqlite3.connect(str(cache_path), timeout=30.0)) as conn, conn:
        conn.execute("PRAGMA journal_mode=WAL")
        current_version = conn.execute("PRAGMA user_version").fetchone()[0]
        if current_version != CACHE_SCHEMA_VERSION:
            conn.execute("DROP TABLE IF EXISTS article_cache")
            conn.execute(f"PRAGMA user_version = {CACHE_SCHEMA_VERSION}")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS article_cache (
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

        root_str = str(root)
        cached_rows = {
            row[0]: row
            for row in conn.execute(
                """
                SELECT rel_path, mtime_ns, size, title, stem, tags_json,
                       permalink, body, frontmatter_error, metadata_json
                FROM article_cache
                WHERE repo_root = ?
                """,
                (root_str,),
            ).fetchall()
        }

        current_rel_paths: set[str] = set()
        articles: list[ArticleRecord] = []
        upserts: list[tuple] = []

        for md_path in files:
            rel_path = md_path.relative_to(root).as_posix()
            current_rel_paths.add(rel_path)
            stat = md_path.stat()
            existing = cached_rows.get(rel_path)

            if existing and existing[1] == stat.st_mtime_ns and existing[2] == stat.st_size:
                articles.append(
                    ArticleRecord(
                        path=rel_path,
                        title=existing[3],
                        stem=existing[4],
                        tags=json.loads(existing[5]),
                        permalink=existing[6],
                        body=existing[7],
                        frontmatter_error=existing[8],
                        metadata=json.loads(existing[9]),
                    )
                )
            else:
                art = _article_from_file(root, md_path)
                articles.append(art)
                upserts.append(
                    (
                        root_str,
                        rel_path,
                        stat.st_mtime_ns,
                        stat.st_size,
                        art.title,
                        art.stem,
                        json.dumps(art.tags),
                        art.permalink,
                        art.body,
                        art.frontmatter_error,
                        json.dumps(art.metadata, default=str),
                    )
                )

        if upserts:
            conn.executemany(
                """
                INSERT INTO article_cache (
                    repo_root, rel_path, mtime_ns, size, title, stem,
                    tags_json, permalink, body, frontmatter_error, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo_root, rel_path) DO UPDATE SET
                    mtime_ns = excluded.mtime_ns,
                    size = excluded.size,
                    title = excluded.title,
                    stem = excluded.stem,
                    tags_json = excluded.tags_json,
                    permalink = excluded.permalink,
                    body = excluded.body,
                    frontmatter_error = excluded.frontmatter_error,
                    metadata_json = excluded.metadata_json
                """,
                upserts,
            )

        # Prune deleted files only when scanning full repo (not a single domain slice)
        if not domain:
            stale = [p for p in cached_rows if p not in current_rel_paths]
            if stale:
                conn.executemany(
                    "DELETE FROM article_cache WHERE repo_root = ? AND rel_path = ?",
                    [(root_str, p) for p in stale],
                )

    return articles
