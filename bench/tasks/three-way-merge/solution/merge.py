"""Three-way merge of line-based text (diff3 style)."""

from __future__ import annotations

from dataclasses import dataclass

from .diff import line_matcher
from .text import ensure_newline, split_lines

OURS_MARKER = "<<<<<<< ours\n"
BASE_MARKER = "||||||| base\n"
SEPARATOR = "=======\n"
THEIRS_MARKER = ">>>>>>> theirs\n"


@dataclass(frozen=True)
class Conflict:
    start: int
    base: list[str]
    ours: list[str]
    theirs: list[str]


@dataclass(frozen=True)
class MergeResult:
    text: str
    conflicts: list[Conflict]

    @property
    def clean(self) -> bool:
        return not self.conflicts


def _sync_regions(base, ours, theirs):
    """(base_start, base_end, ours_start, theirs_start) of base lines kept by both sides."""
    a_blocks = line_matcher(base, ours).get_matching_blocks()
    b_blocks = line_matcher(base, theirs).get_matching_blocks()
    ia = ib = 0
    regions = []
    while ia < len(a_blocks) and ib < len(b_blocks):
        a_base, a_side, a_len = a_blocks[ia]
        b_base, b_side, b_len = b_blocks[ib]
        lo = max(a_base, b_base)
        hi = min(a_base + a_len, b_base + b_len)
        if lo < hi:
            regions.append((lo, hi, a_side + lo - a_base, b_side + lo - b_base))
        if a_base + a_len < b_base + b_len:
            ia += 1
        else:
            ib += 1
    regions.append((len(base), len(base), len(ours), len(theirs)))
    return regions


def merge3(base: str, ours: str, theirs: str) -> MergeResult:
    b, o, t = split_lines(base), split_lines(ours), split_lines(theirs)
    out: list[str] = []
    conflicts: list[Conflict] = []
    zb = zo = zt = 0
    for base_start, base_end, ours_start, theirs_start in _sync_regions(b, o, t):
        base_chunk = b[zb:base_start]
        ours_chunk = o[zo:ours_start]
        theirs_chunk = t[zt:theirs_start]
        if ours_chunk == theirs_chunk:
            out += ours_chunk
        elif ours_chunk == base_chunk:
            out += theirs_chunk
        elif theirs_chunk == base_chunk:
            out += ours_chunk
        else:
            conflicts.append(Conflict(zb, base_chunk, ours_chunk, theirs_chunk))
            out.append(OURS_MARKER)
            out += [ensure_newline(line) for line in ours_chunk]
            out.append(BASE_MARKER)
            out += [ensure_newline(line) for line in base_chunk]
            out.append(SEPARATOR)
            out += [ensure_newline(line) for line in theirs_chunk]
            out.append(THEIRS_MARKER)
        size = base_end - base_start
        out += b[base_start:base_end]
        zb, zo, zt = base_end, ours_start + size, theirs_start + size
    return MergeResult("".join(out), conflicts)
