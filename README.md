# teams-wiki

Fixed compile pipeline for a team wiki. The stages do not change. A config file chooses which directories to compile, which content to extract, and how the wiki graph is built.

The compile result is JSON. An MCP server and a document UI can read it later. This repository does not implement those, and it does not implement team permissions.

## Stages

Every compile runs these stages in order:

1. **Discover** files under the configured source directories.
2. **Extract** only the selected content kinds.
3. **Build the graph** from the extracted documents. The graph stage does not read the files again.

`wiki-compile` writes one JSON object with `documents`, `graph`, and `warnings`.

## Config

Copy [`examples/team-wiki/wiki.config.toml`](examples/team-wiki/wiki.config.toml). Paths in `sources` are relative to the workspace root. Include and exclude globs are relative to that source directory. `.git`, `.hg`, and `.svn` are never walked, and directory symlinks are not followed.

```toml
[[sources]]
path = "docs"
include = ["**/*.md", "**/*.mdx"]
exclude = ["drafts/**"]

[extraction]
select = ["title", "frontmatter", "headings", "wikilinks", "markdown_links", "tags"]

[graph]
link_edges = true
link_kinds = ["wikilinks", "markdown_links"]
unresolved_links = "stub" # or "ignore"
tag_nodes = false
heading_nodes = false
directory_nodes = false
```

JSON config is accepted when the file ends in `.json`. Unknown keys are errors. `graph.tag_nodes` requires `tags` in `extraction.select`, `graph.heading_nodes` requires `headings`, and each `graph.link_kinds` entry must be selected too.

### Extraction

| Kind | What it publishes |
| --- | --- |
| `title` | Frontmatter title, otherwise the first heading, otherwise the file stem |
| `frontmatter` | A scalar map: strings, booleans, numbers, and lists of scalars |
| `headings` | ATX headings outside fenced code, with a stable anchor |
| `wikilinks` | `[[target]]`, plus an optional anchor and label. Embeds and code are ignored |
| `markdown_links` | Inline links, including the target path, anchor, and label |
| `tags` | Frontmatter `tags` or `tag`, plus inline `#tags` outside code |
| `code` | Fenced code blocks |

`code` is off unless you select it. The other kinds are on when `extraction.select` is omitted. Page aliases are read from `frontmatter.aliases` only when `frontmatter` is selected.

### Graph

Page nodes are always created, one per compiled document. The page label is the extracted title when `title` is selected, otherwise the page id's last segment.

- **Links.** Wikilinks resolve to an exact page id, then a unique path suffix (`[[setup]]` matches `docs/setup` when that suffix is unique), then a frontmatter alias. An exact page id wins over another page's suffix. Ambiguous names do not guess. A same-page anchor such as `[[#section]]` stays in the extract and does not create an edge. Markdown links resolve relative to the source file. A target with no suffix, or with `.md` / `.mdx`, is a page; other suffixes, such as images, stay in the extract and do not become nodes. `unresolved_links = "stub"` adds a placeholder page; `ignore` drops the edge.
- **Tags.** One node per tag, and an edge from each page that extracted it.
- **Headings.** A node per heading, nested under the page or the parent heading.
- **Directories.** A node per directory that contains a compiled page, with `contains` edges.

## Run

Requires Python 3.11 or newer.

```bash
pip install -e ".[dev]"
wiki-compile --config examples/team-wiki/wiki.config.toml --root examples/team-wiki --out .wiki/compile.json
```

The same entry point is `python -m teams_wiki`.

## Tests

```bash
pytest
```
