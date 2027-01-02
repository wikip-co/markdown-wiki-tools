# markdown-wiki-tools diagrams

Visual maps of the indexing, reference lookup, linting, and cache paths alongside [[operation|the operating guide]].

The [editable gallery](https://github.com/wikip-co/markdown-wiki-tools/tree/main/docs/diagrams) holds the source specs, Mermaid files, and TLA+ cache verification report.

## Architecture

Inputs, BOM-safe frontmatter parsing, schema v2 SQLite cache, search/reference checks, and PR lint gate.

![markdown-wiki-tools Architecture](../docs/diagrams/architecture.png)

## Flow and failure paths

Step-by-step cache validation, parse path, and command dispatch.

![markdown-wiki-tools Flow and failure paths](../docs/diagrams/flow.png)

## Module dependencies

Python package dependencies from the CLI to parsers, models, and analyzers.

![markdown-wiki-tools Module dependencies](../docs/diagrams/modules.png)

## Command entry points

CLI subcommands and their structured JSON outputs.

![markdown-wiki-tools Command entry points](../docs/diagrams/cli.png)

## State machine

Lifecycle of a Markdown file in the index and cache.

![markdown-wiki-tools State machine](../docs/diagrams/lifecycle.png)

## Checked statechart

Bounded TLA+ model checking when a cached article record can be reused.

![markdown-wiki-tools Checked statechart](../docs/diagrams/statechart.png)
