# Resolve a subject and citation

[[src/markdown_wiki_tools/index.py#load_articles]] reads the Markdown collection and can reuse cached records.

[[src/markdown_wiki_tools/frontmatter.py]] handles page metadata. Check the chosen repository and domain before comparing hits across runs.

Use [[src/markdown_wiki_tools/search.py]] to investigate candidate destinations. Reference identity is a separate question. [[src/markdown_wiki_tools/refs.py#check_reference]] uses normalized identifiers and links. A synonym can suggest a page even when the citation is absent.

## Troubleshooting and verification

Compare a fresh parse with an indexed search after changing a heading, alias or footnote.

Use the existing citation to inspect the outcome already covered. A paper can support more than one distinct statement.

Inspect [[src/markdown_wiki_tools/lint.py]] for formatting failures and [[src/markdown_wiki_tools/tags.py]] for inconsistent vocabulary. Resolve ambiguous destinations before handing a path to the publisher. Recheck the final diff against the same content revision.

See [[diagrams|the system views]] and [[lat|the component overview]].
