# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which item kinds a line of play could mean (Zephyrex RPG, 2026-12-03: "grabs a tankard off the
table", "scoops up the coins"), ranked by how a record's key (its name or an alias, as WorldKeys
normalises it) meets the line:

- 0, whole: the key is a run of the line's words ("tankard");
- 1, inflected: it is once a word is made singular or plural ("coins" → "coin");
- 2, partial: it shares a word with the line, stopwords and words under 3 letters aside ("coins" →
  "coin purse").

English inflection only, by rule, never a dictionary: "knives" in a line meets "knife" (not the
reverse), and "mice" never meets "mouse"."""

from itertools import product
from typing import Optional

from zephyrex.extensions.wiki_shared.WorldKeys import MAX_WORDS, normalised, text_grams  # type: ignore[import-not-found]

WHOLE, INFLECTED, PARTIAL = 0, 1, 2
# Variants are tried for runs of at most this many words (3 variants a word: 27 runs at most).
INFLECTED_WORDS = 3
PARTIAL_LETTERS = 3
STOPWORDS = frozenset(
    "a an and any at by for from get gets got grab grabs her his in into it its my of off on onto or our out over pick picks "
    "picked some take takes took that the their them these this those to up with".split()
)
_SIBILANT = ("s", "x", "z", "ch", "sh")


def singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ves"):
        return word[:-3] + "fe" if word.endswith("ives") else word[:-3] + "f"
    if len(word) > 3 and word.endswith("es") and word[:-2].endswith(_SIBILANT):
        return word[:-2]
    if len(word) > 2 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def plural(word: str) -> str:
    if len(word) > 2 and word.endswith("y") and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    if word.endswith(_SIBILANT):
        return word + "es"
    return word + "s"


def inflections(word: str) -> set[str]:
    """The word, its singular and its plural (each by rule)."""
    if not word.isalpha():
        return {word}
    alone = singular(word)
    return {word, alone, plural(alone)}


def inflected_grams(text: str) -> set[str]:
    """Runs of the line's words (at most INFLECTED_WORDS) with any word made singular or plural, the
    line's own runs left out."""
    words = normalised(text).split()
    found: set[str] = set()
    for start in range(len(words)):
        for size in range(1, min(INFLECTED_WORDS, MAX_WORDS) + 1):
            if start + size > len(words):
                break
            found.update(" ".join(run) for run in product(*(sorted(inflections(word)) for word in words[start : start + size])))
    return found - text_grams(text)


def content_words(text: str) -> set[str]:
    """The line's words that a partial match counts, with their inflections."""
    found: set[str] = set()
    for word in normalised(text).split():
        if len(word) >= PARTIAL_LETTERS and word not in STOPWORDS:
            found |= {one for one in inflections(word) if one not in STOPWORDS}
    return found


def key_tier(key: str, grams: set[str], inflected: set[str], words: set[str]) -> Optional[tuple[int, int]]:
    """(tier, words of the key the line meets) for a normalised key, or none when it doesn't meet
    the line. ``grams``, ``inflected`` and ``words`` are text_grams, inflected_grams and
    content_words of the line."""
    size = len(key.split())
    if key in grams:
        return WHOLE, size
    if key in inflected:
        return INFLECTED, size
    shared = sum(1 for word in key.split() if word in words)
    return (PARTIAL, shared) if shared else None
