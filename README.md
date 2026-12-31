# markdown-wiki-tools

[Published guide](https://wikip-co.github.io/markdown-wiki-tools/) · [Component guide](lat.md/lat.md) · [Research handbook](https://wikip-co.github.io/wikip-research-project/)

[Architecture, commands, modules and behavior diagrams](docs/diagrams/README.md)

Standalone CLI and Python library for indexing, searching, entity matching, linting, auditing tags, and deduplicating citations across YAML-frontmatter Markdown wiki repositories.

## Features

- **Minimal runtime footprint**: `PyYAML` + Python 3.12 stdlib only.
- **Leak-free incremental indexing**: In-memory by default (safe for ephemeral temp checkouts/worktrees) with an explicit opt-in `--cache <sqlite-path>` incremental mtime+size cache.
- **Weighted search & entity matching**: `all` / `any` / `phrase` full-text search across `title`, `tags`, `path`, `body`, plus title/entity candidate matching for routing incoming research articles.
- **Comprehensive linting**: YAML frontmatter syntax, required `title`/`tags`, duplicate tags, empty bodies, duplicate `permalink`/routes, and undefined/unused `[^n]` footnotes.
- **Tag taxonomy tools**: Frequency inventory, fuzzy tag suggestions, and case/punctuation variant auditing (`audit-tags`).
- **Citation deduplication (`check-ref`)**: Scans Markdown links and numbered footnotes for existing URLs, DOIs, PMIDs, PMC IDs, or reference titles with exact file paths and footnote numbers.

## Installation

```bash
uv sync
uv sync --group dev  # pytest + ruff
```

## CLI Usage

```bash
# Weighted search
markdown-wiki-tools search "anti inflammatory" --repo ./wiki --mode phrase --fields title,tags

# Match an incoming article to existing wiki pages
markdown-wiki-tools match --repo ./wiki --domain "Natural Healing" \
  --title "Curcumin Reduces CRP in Adults" --hint "Curcumin"

# Lint frontmatter, duplicate routes, and footnotes (exit 1 on issues in CI)
markdown-wiki-tools lint --repo ./wiki --fail-on-issues

# Audit tag variants and get fuzzy tag suggestions
markdown-wiki-tools audit-tags --repo ./wiki
markdown-wiki-tools tags --repo ./wiki --suggest "anti inflam"

# Check if a DOI, PMID, PMC ID, or URL is already cited anywhere in the repo
markdown-wiki-tools check-ref "10.1371/journal.pone.0123456" --repo ./wiki
```

## Tests & Scale Benchmark

```bash
uv run pytest -v
uv run python benchmarks/bench_offline.py --articles 2000
```

## License

MIT
