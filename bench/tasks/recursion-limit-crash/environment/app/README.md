# outliner

Nested documents written as indented outlines (see `examples/handbook.outline`), rendered
to HTML, Markdown, a table of contents, a flat index or statistics. The docs pipeline runs
it on every outline in the wiki repository.

```
python -m outliner examples/handbook.outline --format html|md|toc|flat|outline|stats [--max-depth N] [--numbered]
```

Library API (all in `outliner`): `parse`, `Document`, `Section`, `render_html`,
`render_markdown`, `toc_entries`, `render_toc`, `flatten`, `render_flat`, `to_outline`,
`stats`, `render_stats`, `prune`, `strip_bodies`, `assign_anchors`, `section_numbers`,
`slugify`.

Tests: `python -m pytest`.
