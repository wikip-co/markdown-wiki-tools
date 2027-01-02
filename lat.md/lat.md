# markdown-wiki-tools

Read-only indexer, search engine, linter, and citation deduplicator for Markdown wiki repositories.

## What it owns

Maps a content checkout into verified article records without ever modifying wiki files.

| Step | Module | Output / safety stop |
| --- | --- | --- |
| Parse metadata | [[src/markdown_wiki_tools/frontmatter.py]] | Strips UTF-8 BOM, flags unclosed `---`, normalizes dates to ISO strings |
| Load & cache | [[src/markdown_wiki_tools/index.py#load_articles]] | In-memory or SQLite WAL cache (schema v2, `closing()`) |
| Match pages | [[src/markdown_wiki_tools/search.py]] | Ranked page and parent-page candidates; leaves ambiguity to editors |
| Check citations | [[src/markdown_wiki_tools/refs.py#check_reference]] | Exact canonical DOI, PMID, PMCID, and balanced-URL matches |
| Lint & audit | [[src/markdown_wiki_tools/lint.py]], [[src/markdown_wiki_tools/tags.py]] | Fenced-code-aware lint issues and tag-variant reports |
| PR gate | `ci/content-pull-request.yml` | Blocks new frontmatter, title, or undefined-footnote errors on changed pages |

See the [system handbook](https://wikip-co.github.io/wikip-research-project/) for handoffs and [component diagrams](https://github.com/wikip-co/markdown-wiki-tools/tree/main/docs/diagrams) for visual maps.

## Operating rule

Refresh the index whenever the content checkout moves, and treat similar names as distinct substances until verified.

- A cached lookup must match a fresh parse; schema v2 automatically rebuilds older cache tables.
- A page name or synonym match never implies the paper is already cited, and an existing citation may cover a different outcome.

## Verification

Run the offline unit and regression suites against synthetic fixtures before changing parser or reference rules.

- Run `uv run pytest -v` covering [[tests/test_wiki_tools.py]] and [[tests/test_audit_regressions.py]].
- Compare cached (`--cache`) and uncached runs after changing frontmatter or reference normalization.

## Explore

Follow one end-to-end lookup or browse the architecture diagrams.

- [[operation|Resolve a subject and citation]]
- [[diagrams|Architecture and behavior]]
- [All components](https://wikip-co.github.io/wikip-research-project/repositories/)
