# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest
from zephyrex.extensions.wiki_shared.ItemWords import (  # type: ignore[import-not-found]
    INFLECTED,
    PARTIAL,
    WHOLE,
    content_words,
    inflected_grams,
    key_tier,
    plural,
    singular,
)
from zephyrex.extensions.wiki_shared.WorldKeys import text_grams  # type: ignore[import-not-found]


@pytest.mark.parametrize(
    ("many", "one"),
    [("coins", "coin"), ("torches", "torch"), ("boxes", "box"), ("rubies", "ruby"), ("glass", "glass"), ("tankard", "tankard")],
)
def test_singular_and_plural_by_rule(many: str, one: str) -> None:
    assert singular(many) == one
    if many != one:
        assert plural(one) == many


def test_an_f_plural_is_made_singular_only() -> None:
    assert (singular("knives"), singular("wolves"), plural("knife")) == ("knife", "wolf", "knifes")


def tier(key: str, line: str) -> object:
    return key_tier(key, text_grams(line), inflected_grams(line), content_words(line))


def test_a_line_meets_a_key_whole_then_inflected_then_partly() -> None:
    line = "Rook grabs a tankard off the table and scoops up the coins"
    assert tier("tankard", line) == (WHOLE, 1)
    assert tier("coin", line) == (INFLECTED, 1)
    assert tier("tankards", line) == (INFLECTED, 1)
    assert tier("coin purse", line) == (PARTIAL, 1)
    # Stopwords and short words never make a partial match.
    assert tier("bag of holding", line) is None
    assert tier("eye of vecna", line) is None


def test_a_longer_run_inflects_any_word() -> None:
    assert tier("potion of healing", "she drinks the potions of healing") == (INFLECTED, 3)
    assert tier("copper piece", "a handful of copper pieces") == (INFLECTED, 2)
    assert "copper pieces" not in inflected_grams("a handful of copper pieces")
