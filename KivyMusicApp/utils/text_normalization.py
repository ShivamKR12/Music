"""Unicode-safe text normalization for cross-provider matching.

The previous ASCII-only regex collapsed Devanagari/Punjabi/Japanese titles to
an empty string, making `'' in ''` match unrelated songs. All matching and
deduplication should use these helpers instead.
"""

from __future__ import annotations

import unicodedata


def normalize_text(value: object) -> str:
    """Return a case-folded alphanumeric key that preserves all scripts."""
    text = unicodedata.normalize("NFKC", str(value or ""))
    return "".join(
        ch.casefold()
        for ch in text
        if ch.isalnum() or unicodedata.category(ch).startswith("M")
    )


def titles_match(query_title: str, result_title: str) -> bool:
    """True only when both non-empty normalized titles contain one another."""
    query_key = normalize_text(query_title)
    result_key = normalize_text(result_title)
    if not query_key or not result_key:
        return False
    return query_key in result_key or result_key in query_key
