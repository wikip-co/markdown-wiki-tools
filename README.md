# markdown-wiki-tools

[Published guide](https://wikip-co.github.io/markdown-wiki-tools/) · [Component guide](lat.md/lat.md) · [Research handbook](https://wikip-co.github.io/wikip-research-project/)

[Architecture, commands, modules and behavior diagrams](docs/diagrams/README.md)

Read-only CLI and Python library for indexing, searching, entity matching, linting, auditing tags, and deduplicating citations across YAML-frontmatter Markdown wiki repositories.

## At a Glance

| Stage | What happens | Safety guarantee |
| --- | --- | --- |
| **Inputs** | Markdown repo (`--repo`), optional `--domain`, optional `--cache <sqlite>` | Never edits or rewrites wiki files |
| **Parse & Cache** | Strips UTF-8 BOM, flags unclosed `---` frontmatter, normalizes YAML dates to ISO strings, caches with SQLite WAL schema v2 (`contextlib.closing`) | Cached and fresh parses return identical metadata; stale schemas auto-rebuild |
| **Search & Match** | Weighted `all`/`any`/`phrase` search plus entity/alias and parent-page suggestions | Ambiguous matches stay visible for an editor |
| **Citation Check** | `check-ref` extracts Markdown links, bare URLs with balanced parentheses, and bare DOIs, PMIDs, and PMCIDs | Canonical identifier matching prevents substring false positives |
| **Lint & Tags** | Validates frontmatter, titles, duplicate routes, footnotes (skipping fenced code blocks), and tag variants | Exits non-zero with `--fail-on-issues`; PR workflow blocks only new errors on changed pages |

## Key Features

- **Minimal runtime footprint**: `PyYAML` + Python 3.12 stdlib only.
- **Leak-free incremental indexing (`index.py`)**: In-memory by default (safe for ephemeral temp checkouts/worktrees) with opt-in `--cache <sqlite-path>` mtime+size caching, WAL mode, automatic schema v2 migration (`PRAGMA user_version`), and deterministic connection closing via `contextlib.closing`.
- **Consistent frontmatter parsing (`frontmatter.py`)**: Strips UTF-8 BOM, reports unclosed `---` delimiters as `unclosed frontmatter`, and normalizes YAML `date`/`datetime` scalars to ISO strings so cached and uncached runs agree.
- **Canonical citation deduplication (`refs.py`)**: `check-ref` scans Markdown links, balanced-parenthesis URLs (such as Elsevier/Oxford links), and bare `10.xxxx/...` DOIs, `PMID:` tokens, and `PMC` IDs with exact file paths and footnote numbers.
- **Fenced-code-aware linting (`lint.py`)**: Checks YAML frontmatter syntax, required `title`/`tags`, duplicate tags, empty bodies, duplicate `permalink`/routes, and undefined/unused `[^n]` footnotes while ignoring triple-backtick and tilde code fences.
- **Non-mutating PR lint workflow (`ci/content-pull-request.yml`)**: Active GitHub Actions template for the `content` repository that fails a PR only when changed Markdown files introduce `invalid_frontmatter`, `missing_or_invalid_title`, or `undefined_footnotes` (never rewrites articles or blocks on legacy unused footnotes).
- **Weighted search & tag taxonomy (`search.py`, `tags.py`)**: Full-text search across `title`, `tags`, `path`, and `body`, parent-page suggestions for explicit nanoformulations, frequency inventory, fuzzy tag suggestions, and case/punctuation variant auditing (`audit-tags`).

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
