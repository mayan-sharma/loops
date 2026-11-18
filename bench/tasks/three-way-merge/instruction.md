# Add three-way merge to minivcs

Two people can now edit the same document offline, and when they sync we need to merge their
versions against the version they both started from. Please add a new module
`minivcs/merge.py` with a diff3-style line merge:

```python
from minivcs.merge import merge3, MergeResult, Conflict

result = merge3(base, ours, theirs)   # three str documents
result.text        # str: the merged document, with conflict blocks where needed
result.conflicts   # list[Conflict], in document order ([] for a clean merge)
result.clean       # bool property: True when there are no conflicts
```

`merge3`, `MergeResult` and `Conflict` should also be importable from the `minivcs` package
itself. `MergeResult` and `Conflict` are dataclasses with exactly these fields (in this order):

- `MergeResult(text: str, conflicts: list[Conflict])`, plus the read-only property `clean`.
- `Conflict(start: int, base: list[str], ours: list[str], theirs: list[str])`: `start` is the
  0-based index in the base document's lines where the conflicting region begins; `base`, `ours`
  and `theirs` are that region's lines from each version, exactly as produced by `split_lines`
  (with their `"\n"`, and without the newline fix described below).

## How to merge

The merge must give exactly the result of this procedure, so that it agrees with the history
panel's diffs:

1. Split the three documents with `minivcs.text.split_lines` (lines keep their `"\n"`).
2. For each side (ours, theirs), get the matching blocks of base against that side:
   `line_matcher(base_lines, side_lines).get_matching_blocks()` (from `minivcs.diff`; that is
   `difflib.SequenceMatcher(None, base_lines, side_lines, autojunk=False)`). Each block
   `(i, j, n)` means `base_lines[i:i+n] == side_lines[j:j+n]`.
3. **Sync regions** are the stretches of base lines that both sides kept. Walk the two block
   lists with one index each, starting at the first block of each. At every step take the
   current ours block `(ia, ja, na)` and theirs block `(ib, jb, nb)`; if the base ranges
   `[ia, ia+na)` and `[ib, ib+nb)` overlap in a non-empty range `[lo, hi)`, record the sync region
   base `[lo, hi)`, which is ours lines starting at `ja + (lo - ia)` and theirs lines starting at
   `jb + (lo - ib)`. Then advance the ours index if `ia + na < ib + nb`, otherwise advance the
   theirs index. Stop when either list is exhausted. Finally add an empty sync region at the
   ends of all three documents (base `[len(base), len(base))`, ours at `len(ours)`, theirs at
   `len(theirs)`).
4. Go through the sync regions in order. Before each one there is a chunk of lines from each
   document: from the end of the previous sync region (or the start of the document) up to the
   start of this one. Resolve the chunk:
   - ours chunk == theirs chunk: output it (no change, or the same change on both sides);
   - otherwise, if ours chunk == base chunk: output the theirs chunk (only theirs changed);
   - otherwise, if theirs chunk == base chunk: output the ours chunk (only ours changed);
   - otherwise it is a **conflict**: output a conflict block and record a `Conflict`.

   Then output the sync region's lines.

Chunks are not split or trimmed further, so changes on adjacent lines (with no line both sides
kept in between) conflict, as do two different insertions at the same place, and a deletion
against an edit of the same lines.

## Conflict blocks

A conflict block is these lines, with the base section always included:

```
<<<<<<< ours
...ours chunk...
||||||| base
...base chunk...
=======
...theirs chunk...
>>>>>>> theirs
```

Each marker is exactly the text shown followed by `"\n"`. A section may be empty (for example
the base section of two different insertions). Inside a conflict block every line ends with
`"\n"`: if a chunk's last line has none (the last line of a file without a final newline), a
`"\n"` is added after it in `text` so the next marker starts on its own line. Outside conflict
blocks lines are copied unchanged, so a clean merge keeps a missing final newline.

## Examples

```python
>>> merge3("a\nb\nc\nd\ne\n", "a\nB\nc\nd\ne\n", "a\nb\nc\nD\ne\n").text
'a\nB\nc\nD\ne\n'

>>> r = merge3("a\nb\nc\n", "a\nours\nc\n", "a\ntheirs\nc\n")
>>> r.text
'a\n<<<<<<< ours\nours\n||||||| base\nb\n=======\ntheirs\n>>>>>>> theirs\nc\n'
>>> r.conflicts
[Conflict(start=1, base=['b\n'], ours=['ours\n'], theirs=['theirs\n'])]

>>> # adjacent edits: lines 2 and 3 changed on different sides, nothing kept in between
>>> r = merge3("a\nb\nc\nd\n", "a\nX\nc\nd\n", "a\nb\nY\nd\n")
>>> r.text
'a\n<<<<<<< ours\nX\nc\n||||||| base\nb\nc\n=======\nb\nY\n>>>>>>> theirs\nd\n'
>>> r.conflicts
[Conflict(start=1, base=['b\n', 'c\n'], ours=['X\n', 'c\n'], theirs=['b\n', 'Y\n'])]

>>> merge3("a\nb\nc\n", "a\nc\n", "a\nc\n").text        # same deletion on both sides
'a\nc\n'

>>> merge3("a\nb", "a\nB", "a\nC").text                 # no final newline
'a\n<<<<<<< ours\nB\n||||||| base\nb\n=======\nC\n>>>>>>> theirs\n'
```

Please keep the existing modules' behaviour and public API unchanged.
