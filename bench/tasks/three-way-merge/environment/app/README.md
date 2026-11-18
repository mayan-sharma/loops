# minivcs

The version-control core behind the document editor's history panel. Documents are plain
text, stored as content-addressed blobs; the history panel shows line diffs between them.

```python
from minivcs import BlobStore, diff_stats, unified_diff

store = BlobStore(".minivcs")
v1 = store.put("title\nbody\n")
v2 = store.put("title\nnew body\n")
diff_stats(store.get(v1), store.get(v2))        # (1, 1)
print(unified_diff(store.get(v1), store.get(v2), path="notes.md"))
```

Modules:

- `minivcs.text`: `split_lines` / `join_lines` (lines keep their `"\n"`), `ensure_newline`.
- `minivcs.diff`: `diff_hunks`, `diff_stats`, `unified_diff`, and `line_matcher`, the
  `difflib.SequenceMatcher` setup (`autojunk=False`) every line diff uses.
- `minivcs.store`: `BlobStore` (`put`, `get`, `in`, `ids`) and `blob_id`.

Roadmap: three-way merge, so two people editing the same document offline can be merged.

Run the tests with `python -m pytest tests`.
