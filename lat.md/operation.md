# Resolve a subject and citation

Load the target checkout with [[src/markdown_wiki_tools/index.py#load_articles]] before searching destinations or checking citations.

- **Inputs:** `--repo <path>`, optional `--domain <dir>`, and optional `--cache <sqlite-path>`.
- **Default mode:** Pure in-memory parse so ephemeral worktrees never leave cache files behind.
- **Cached mode:** Uses SQLite WAL mode, `contextlib.closing` for deterministic cleanup, and `PRAGMA user_version` schema v2 (auto-dropping older cache tables).

## Frontmatter parsing

[[src/markdown_wiki_tools/frontmatter.py]] normalizes every Markdown file before indexing or linting.

- Strips leading UTF-8 BOM (`\ufeff`) and converts CRLF line endings.
- Reports an opening `---` without a closing fence as `unclosed frontmatter`.
- Converts YAML `date` and `datetime` scalars to ISO strings so cached JSON and fresh parses return identical values.

## Destination matching and reference lookup

Keep destination matching and citation identity as two separate checks.

- **Page candidates:** [[src/markdown_wiki_tools/search.py]] ranks matches across `title`, `tags`, `path`, and `body`, and suggests parent pages for explicit nanoformulations without substring guessing.
- **Citation identity:** [[src/markdown_wiki_tools/refs.py#check_reference]] extracts Markdown links, balanced-parenthesis bare URLs, and bare DOIs, PMIDs, and PMCIDs outside URLs.
- **Safety stop:** A synonym can suggest a page even when the citation is absent, and an existing citation can support more than one distinct statement.

## Linting and pull-request gate

Inspect structural health with [[src/markdown_wiki_tools/lint.py]] and taxonomy drift with [[src/markdown_wiki_tools/tags.py]].

- **Fenced code skip:** Footnote checks ignore triple-backtick and tilde code blocks so code examples never raise false footnote errors.
- **PR workflow:** `ci/content-pull-request.yml` (active in the `content` repository) runs read-only linting and blocks a PR only when changed Markdown files introduce `invalid_frontmatter`, `missing_or_invalid_title`, or `undefined_footnotes`.

## Troubleshooting and verification

Compare a fresh parse against a cached run after editing a heading, alias, frontmatter block, or footnote.

- Run `uv run pytest -v` to exercise [[tests/test_wiki_tools.py]], [[tests/test_oup.py]], and [[tests/test_audit_regressions.py]].
- Resolve ambiguous destinations before handing a target path to the publisher, and recheck the final diff against the same content revision.

See [[diagrams|the system views]] and [[lat|the component overview]].
