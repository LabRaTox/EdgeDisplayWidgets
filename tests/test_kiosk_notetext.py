"""The notes' Markdown editor: what the tool bar does to the text, and the
reading view."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shell" / "qml_kiosk"))

import notetext as n


def do(change, marked: str, *args) -> str:
    """Run an edit; `{}` mark the selection and `¦` a bare cursor, before and after."""
    if "{" in marked:
        first, last = marked.index("{"), marked.index("}") - 1
        text = marked.replace("{", "").replace("}", "")
    else:
        first = last = marked.index("¦")
        text = marked.replace("¦", "")
    e = change(text, first, last, *args)
    if e is None:
        return "nothing"
    new = text[:e.start] + e.text + text[e.end:]
    if e.first == e.last:
        return new[:e.first] + "¦" + new[e.first:]
    return new[:e.first] + "{" + new[e.first:e.last] + "}" + new[e.last:]


@pytest.mark.parametrize("before, sign, after", [
    ("a {word} b", "**", "a **{word}** b"),
    ("a **{word}** b", "**", "a {word} b"),
    ("a {**word**} b", "**", "a {word} b"),
    ("a wo¦rd b", "**", "a **wo¦rd** b"),
    ("a **wo¦rd** b", "**", "a wo¦rd b"),
    ("a **{word}** b", "*", "a ***{word}*** b"),
    ("a ***{word}*** b", "*", "a **{word}** b"),
    ("a ***{word}*** b", "**", "a *{word}* b"),
    ("a ¦ b", "**", "a **¦** b"),
    ("a **¦** b", "**", "a ¦ b"),
    ("¦", "*", "*¦*"),
    ("{ word }", "~~", " ~~{word}~~ "),
    ("{- one\n\n- two}", "**", "{- **one**\n\n- **two**}"),
    ("{- **one**\n- **two**}", "**", "{- one\n- two}"),
])
def test_marks(before, sign, after):
    assert do(n.mark, before, sign) == after


@pytest.mark.parametrize("before, kind, after", [
    ("mi¦lk", "bullet", "- mi¦lk"),
    ("- mi¦lk", "bullet", "mi¦lk"),
    ("- mi¦lk", "number", "1. mi¦lk"),
    ("mi¦lk", "box", "☐ mi¦lk"),
    ("☐ mi¦lk", "box", "☑ mi¦lk"),
    ("☑ mi¦lk", "box", "mi¦lk"),
    ("- [ ] mi¦lk", "box", "- [x] mi¦lk"),
    ("{a\n\nb}\nc", "number", "{1. a\n\n2. b}\nc"),
    ("{☐ a\n  ☑ b}", "box", "{a\n  b}"),
    ("¦", "bullet", "- ¦"),
])
def test_lists(before, kind, after):
    assert do(n.listed, before, kind) == after


def test_headings_quotes_and_indents():
    steps = ["Ti¦tle"]
    for _ in range(4):
        steps.append(do(n.heading, steps[-1]))
    assert steps[1:] == ["# Ti¦tle", "## Ti¦tle", "### Ti¦tle", "Ti¦tle"]
    assert do(n.quote, "{a\nb}") == "{> a\n> b}"
    assert do(n.quote, "> a¦") == "a¦"
    assert do(n.indent, "- a¦") == "    - a¦"
    assert do(n.indent, "    - a¦", True) == "- a¦"


def test_links():
    assert do(n.link, "see {here}") == "see [here]({https://})"
    assert do(n.link, "see he¦re", "https://a.org/x") == "see [here]({https://a.org/x})"
    assert do(n.link, "¦", "not one") == "[¦](https://)"
    assert do(n.link, "{https://a.org}") == "[¦](https://a.org)"


def test_blocks_stand_on_their_own_lines():
    # Right under a line of text, --- would turn that line into a heading.
    assert do(n.rule, "te¦xt\nmore") == "text\n\n---\n¦\nmore"
    assert do(n.rule, "¦") == "---\n\n¦"
    assert do(n.rule, "| a¦ |\n| --- |\n| b |\nc") == "| a |\n| --- |\n| b |\n\n---\n¦\nc"
    assert do(n.code, "¦") == "```\n¦\n```\n\n"
    assert do(n.code, "{a\nb}") == "```\n{a\nb}\n```"
    assert do(n.table, "¦", "Col") == "| {Col 1} | Col 2 |\n| --- | --- |\n|  |  |\n\n"


@pytest.mark.parametrize("before, after", [
    ("- a¦", "- a\n- ¦"),
    ("  ☑ a¦b", "  ☑ a\n  ☐ ¦b"),
    ("* [x] a¦", "* [x] a\n* [ ] ¦"),
    ("9. a¦", "9. a\n10. ¦"),
    ("> a¦", "> a\n> ¦"),
    ("x\n- ¦", "x\n¦"),
    ("| a | b |¦", "| a | b |\n| ¦ |  |"),
    ("|  |  |¦", "¦"),
    ("text¦", "nothing"),
    ("¦- a", "nothing"),
    ("```\n- a¦", "nothing"),
    ("```\nx\n```\n- a¦", "```\nx\n```\n- a\n- ¦"),
])
def test_enter_goes_on_with_a_list(before, after):
    assert do(n.newline, before) == after


def test_the_reading_view():
    picture = "0123456789abcdef0123456789abcdef"
    body = (f"one\ntwo\n- item\n☐ open\n  ☑ done\nend\n![x](:/{picture})\n[note](:/{picture})\n"
            f"`==a==` ==b==\n```\n☐ code\n```\n| a |\n| --- |")
    lines = n.rendered(body, "http://h/{id}?w=9").split("\n")
    assert lines[:3] == ["one\u2028", "two", "- item"]
    assert lines[3:7] == ["", "[☐](check:3)&nbsp; open  ",
                          "&nbsp;&nbsp;&nbsp;&nbsp;[☑](check:4)&nbsp; ~~done~~  ", ""]
    assert f"![x](http://h/{picture}?w=9)\u2028" in lines and f"[note](joplin:{picture})\u2028" in lines
    assert "`==a==` **b**" in lines
    assert lines[-5:] == ["```", "☐ code", "```", "| a |", "| --- |"]


def test_ticking_a_line():
    text = "a\n☐ b\n- [x] c"
    for line, new in ((1, "a\n☑ b\n- [x] c"), (2, "a\n☐ b\n- [ ] c")):
        e = n.tick(text, line)
        assert text[:e.start] + e.text + text[e.end:] == new
    assert n.tick(text, 0) is None and n.tick(text, 9) is None


def test_the_list_shows_words_without_signs():
    assert n.plain("# Plan\n- **milk** and *eggs*\n- [x] [shop](https://a.org)\n---\n| a | b |\n| --- | --- |\n`x`") \
        == "Plan milk and eggs ☑ shop a b x"
    assert n.plain("2 * 3 * 4 snake_case") == "2 * 3 * 4 snake_case"
