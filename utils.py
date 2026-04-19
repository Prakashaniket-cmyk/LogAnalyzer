"""Small utility helpers used by the production analyzer.
Keep these pure and well-documented so tests can validate behavior easily.
"""
from typing import List, Tuple, Dict, Any
import re
import pandas as pd


def search_regex(text: str, pattern: str):
    """Return the regex groups for the first match or None.
    Mirrors the behaviour used in the original analyzer but lives here for reuse.
    """
    if text is None:
        return None
    m = re.search(pattern, text)
    if m:
        groups = m.groups()
        return groups if groups else True
    return None


def pairwise_sum(starts: List[pd.Timestamp], ends: List[pd.Timestamp]) -> pd.Timedelta:
    """Match each start to the earliest end >= start and sum durations.
    This is a pure function with no side-effects; tests assert it behaves deterministically.
    """
    starts = sorted([s for s in starts if s is not None])
    ends = sorted([e for e in ends if e is not None])
    total = pd.Timedelta(0)
    e_idx = 0
    for s in starts:
        while e_idx < len(ends) and ends[e_idx] < s:
            e_idx += 1
        if e_idx >= len(ends):
            break
        e = ends[e_idx]
        dur = e - s
        if dur >= pd.Timedelta(0):
            total += dur
        e_idx += 1
    return total

__all__ = ['search_regex', 'pairwise_sum']
