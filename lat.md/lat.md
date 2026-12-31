# markdown-wiki-tools

Index wiki articles and references to identify possible destinations and duplicate citations.

## Operating rule

The index follows the content checkout. Refresh it after page changes. A similar name may refer to a derivative or a formulation with different ingredients.

Start at [[src/markdown_wiki_tools/index.py#load_articles]]. See the [system handbook](https://wikip-co.github.io/wikip-research-project/) for handoffs and [component diagrams](https://github.com/wikip-co/markdown-wiki-tools/tree/main/docs/diagrams) for the local flow.

## Verification

Compare a cached lookup with a fresh parse and inspect the matching reference. Keep ambiguous names for an editor.

Follow [[tests/test_wiki_tools.py]] for the corresponding check or workflow.

## Explore

Trace one operation across the commands and the component diagrams.

- [[operation|Resolve a subject and citation]]
- [[diagrams|Architecture and behavior]]
- [All components](https://wikip-co.github.io/wikip-research-project/repositories/)
