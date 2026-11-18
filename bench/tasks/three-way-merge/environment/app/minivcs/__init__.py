"""minivcs: the small version-control core behind our document editor's history."""

from .diff import Hunk, diff_hunks, diff_stats, line_matcher, unified_diff
from .store import BlobStore, blob_id
from .text import ensure_newline, join_lines, split_lines

__all__ = [
    "BlobStore", "Hunk", "blob_id", "diff_hunks", "diff_stats", "ensure_newline",
    "join_lines", "line_matcher", "split_lines", "unified_diff",
]
