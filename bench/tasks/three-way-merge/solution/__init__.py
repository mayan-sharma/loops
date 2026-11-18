"""minivcs: the small version-control core behind our document editor's history."""

from .diff import Hunk, diff_hunks, diff_stats, line_matcher, unified_diff
from .merge import Conflict, MergeResult, merge3
from .store import BlobStore, blob_id
from .text import ensure_newline, join_lines, split_lines

__all__ = [
    "BlobStore", "Conflict", "Hunk", "MergeResult", "blob_id", "diff_hunks", "diff_stats",
    "ensure_newline", "join_lines", "line_matcher", "merge3", "split_lines", "unified_diff",
]
