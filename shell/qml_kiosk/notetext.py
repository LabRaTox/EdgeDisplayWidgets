"""Markdown for the notes widget: the tool bar's edits, the look, the reading view.

A note stays the text it is. Joplin keeps Markdown, and so does the widget's
own file, so nothing here converts a note to something else and back. The
tool bar changes the text the way a person would type it, `notelook.py` only
colours it while it is edited, and the reading view is made from it.

Checklist items are ☐ and ☑ in the text, which is what the backend hands out
for `- [ ]` and `- [x]`; both spellings are understood.

The edits are plain functions from a text and a selection to an `Edit`, which
`change()` picks by name. Nothing in here needs Qt.
"""

from __future__ import annotations

import re
from array import array
from dataclasses import dataclass
from typing import Any

INDENT = "    "

#: The start of a line: indent, then a bullet, number or box, then the rest.
LINE = re.compile(r"^(?P<indent>[ \t]*)(?:(?P<box>[☐☑] |[-*+] \[[ xX]\] )|(?P<bullet>[-*+] )|(?P<number>\d{1,9}[.)] ))?")
BOX = re.compile(r"^(?P<indent>[ \t]*)(?:(?P<sign>[☐☑])|[-*+] \[(?P<state>[ xX])\])(?: |$)")
HEADING = re.compile(r"^(#{1,6}) +")
QUOTE = re.compile(r"^> ?")
FENCE = re.compile(r"^ {0,3}(```+|~~~+)")
RULE = re.compile(r"^ {0,3}(?:(?:\* *){3,}|(?:- *){3,}|(?:_ *){3,})$")
TABLE = re.compile(r"^\s*\|.*\|\s*$")
_URL = re.compile(r"^(?:https?://|mailto:)\S+$")


@dataclass(frozen=True)
class Edit:
    """Replace `start` to `end` with `text`, then select `first` to `last`."""

    start: int
    end: int
    text: str
    first: int
    last: int


# -- the tool bar --------------------------------------------------------------

def _word(text: str, at: int) -> tuple[int, int]:
    """The word the cursor is in or touches, or nothing at all."""
    first = last = at
    while first > 0 and (text[first - 1].isalnum() or text[first - 1] == "_"):
        first -= 1
    while last < len(text) and (text[last].isalnum() or text[last] == "_"):
        last += 1
    return first, last


def _lines(text: str, first: int, last: int) -> tuple[int, int]:
    """The whole lines a selection touches."""
    start = text.rfind("\n", 0, first) + 1
    # A selection that ends right after a line break does not mean that line.
    if last > first and text[last - 1] == "\n":
        last -= 1
    end = text.find("\n", last)
    return start, len(text) if end < 0 else end


def _run(text: str, at: int, sign: str, step: int) -> int:
    """How often `sign` stands in a row from `at` on, forwards or backwards."""
    n = 0
    while 0 <= at < len(text) and text[at] == sign:
        n += 1
        at += step
    return n


def _marked(count: int, mark: str) -> bool:
    """Whether that many signs hold `mark`: `***` is bold and italic at once."""
    if mark == "*":
        return count in (1, 3)
    return count >= len(mark)


def mark(text: str, first: int, last: int, sign: str) -> Edit:
    """Bold, italic and the like: around the selection, or around the word the
    cursor is in. A second time takes the marks away."""
    if "\n" in text[first:last]:
        return _mark_lines(text, first, last, sign)
    if first == last:
        at = first
        first, last = _word(text, at)
        if first == last:
            size = len(sign)
            if text[at - size:at] == sign and text[at:at + size] == sign and at >= size:
                return Edit(at - size, at + size, "", at - size, at - size)
            return Edit(at, at, sign * 2, at + size, at + size)
        keep = at - first
    else:
        while first < last and text[first].isspace():
            first += 1
        while last > first and text[last - 1].isspace():
            last -= 1
        keep = None
    size, char = len(sign), sign[0]
    chosen = text[first:last]
    inside = min(_run(chosen, 0, char, 1), _run(chosen, len(chosen) - 1, char, -1))
    outside = min(_run(text, first - 1, char, -1), _run(text, last, char, 1))
    if len(chosen) > 2 * size and _marked(inside, sign):
        new = chosen[size:-size]
        return Edit(first, last, new, first, first + len(new))
    if _marked(outside, sign):
        start = first - size
        if keep is not None:
            return Edit(start, last + size, chosen, start + keep, start + keep)
        return Edit(start, last + size, chosen, start, start + len(chosen))
    new = f"{sign}{chosen}{sign}"
    if keep is not None:
        return Edit(first, last, new, first + size + keep, first + size + keep)
    return Edit(first, last, new, first + size, last + size)


def _body_at(line: str) -> int:
    """Where a line's own words start, after quote, list or heading signs."""
    at = 0
    for pattern in (QUOTE, LINE, HEADING):
        found = pattern.match(line[at:])
        at += found.end() if found else 0
    return at


def _mark_lines(text: str, first: int, last: int, sign: str) -> Edit:
    """Marks do not reach over a line break, so every line gets its own."""
    start, end = _lines(text, first, last)
    parts = []
    for line in text[start:end].split("\n"):
        at = _body_at(line)
        parts.append((line[:at], line[at:].rstrip()))
    size = len(sign)
    done = all(len(body) > 2 * size and body.startswith(sign) and body.endswith(sign)
               for _, body in parts if body)
    new = "\n".join(head + (body[size:-size] if done else f"{sign}{body}{sign}") if body else head
                    for head, body in parts)
    return Edit(start, end, new, start, start + len(new))


def _relined(text: str, first: int, last: int, change: Any) -> Edit:
    """Every touched line through `change(line, index)`; the cursor stays at
    the same word."""
    start, end = _lines(text, first, last)
    old = text[start:end].split("\n")
    lines = [change(line, i) for i, line in enumerate(old)]
    new = "\n".join(lines)
    if first == last:
        at = max(start, first + len(new) - (end - start))
        return Edit(start, end, new, at, at)
    return Edit(start, end, new, start, start + len(new))


def _kind(line: str) -> str:
    found = LINE.match(line)
    return next((k for k in ("box", "bullet", "number") if found and found[k]), "")


def listed(text: str, first: int, last: int, kind: str) -> Edit:
    """Bullets, numbers or boxes for the lines, or none if they have them.
    A single box goes from open to done to none."""
    start, end = _lines(text, first, last)
    lines = text[start:end].split("\n")
    filled = [line for line in lines if line.strip()] or lines
    same = all(_kind(line) == kind for line in filled)
    if kind == "box" and same and len(filled) == 1 and not is_done(filled[0]):
        return _relined(text, first, last, lambda line, _: ticked(line))
    count = 0

    def change(line: str, _: int) -> str:
        nonlocal count
        found = LINE.match(line)
        if not line.strip() and len(lines) > 1:
            return line
        count += 1
        sign = "" if same else {"box": "☐ ", "bullet": "- ", "number": f"{count}. "}[kind]
        return found["indent"] + sign + line[found.end():]

    return _relined(text, first, last, change)


def heading(text: str, first: int, last: int) -> Edit:
    """One level further down with every tap, and none after the third."""
    start, _ = _lines(text, first, last)
    found = HEADING.match(text[start:])
    level = len(found[1]) + 1 if found else 1
    sign = "#" * level + " " if level <= 3 else ""
    return _relined(text, first, last, lambda line, _: sign + HEADING.sub("", line) if line.strip() or first == last else line)


def quote(text: str, first: int, last: int) -> Edit:
    start, end = _lines(text, first, last)
    done = all(line.startswith(">") for line in text[start:end].split("\n"))
    return _relined(text, first, last, lambda line, _: QUOTE.sub("", line) if done else "> " + line)


def indent(text: str, first: int, last: int, back: bool = False) -> Edit:
    def change(line: str, _: int) -> str:
        if back:
            return re.sub(r"^(?:\t| {1,4})", "", line)
        return INDENT + line if line.strip() or first == last else line
    return _relined(text, first, last, change)


def link(text: str, first: int, last: int, address: str = "") -> Edit:
    """`address` is what the clipboard holds, if that is one."""
    if first == last:
        first, last = _word(text, first)
    chosen = text[first:last]
    if _URL.match(chosen):
        return Edit(first, last, f"[]({chosen})", first + 1, first + 1)
    url = address if _URL.match(address) else "https://"
    new = f"[{chosen}]({url})"
    if not chosen:
        return Edit(first, last, new, first + 1, first + 1)
    at = first + len(chosen) + 3
    return Edit(first, last, new, at, at + len(url))


def _block(text: str, at: int, new: str) -> tuple[int, int, str, int]:
    """A block on lines of its own, a blank one before and after it. Returns
    the place, the text and where in it the block starts."""
    start, end = _lines(text, at, at)
    if text[start:end].strip():
        start = end
        before = "\n\n"
        # Not into the middle of a table: after its last row.
        if TABLE.match(text[_lines(text, at, at)[0]:end]):
            while end < len(text):
                last = _lines(text, end + 1, end + 1)[1]
                if not TABLE.match(text[end + 1:last]):
                    break
                start = end = last
    else:
        before = "" if start == 0 or text[:start].endswith("\n\n") else "\n"
    after = "" if text[end:].startswith("\n\n") else "\n" if text[end:].startswith("\n") else "\n\n"
    return start, end, before + new + after, len(before)


def code(text: str, first: int, last: int) -> Edit:
    """A block of code: the chosen lines, or an empty one to type into."""
    if first != last:
        start, end = _lines(text, first, last)
        new = f"```\n{text[start:end]}\n```"
        return Edit(start, end, new, start + 4, start + len(new) - 4)
    start, end, new, at = _block(text, first, "```\n\n```")
    return Edit(start, end, new, start + at + 4, start + at + 4)


def rule(text: str, first: int, last: int) -> Edit:
    start, end, new, _ = _block(text, last, "---")
    return Edit(start, end, new, start + len(new), start + len(new))


def table(text: str, first: int, last: int, name: str) -> Edit:
    start, end, new, at = _block(text, last, f"| {name} 1 | {name} 2 |\n| --- | --- |\n|  |  |")
    begin = start + at + 2
    return Edit(start, end, new, begin, begin + len(name) + 2)


def insert(text: str, first: int, last: int, new: str) -> Edit:
    return Edit(first, last, new, first + len(new), first + len(new))


def in_code(text: str, at: int) -> bool:
    """Whether that place is inside a block of code."""
    fence = ""
    for line in text[:text.rfind("\n", 0, at) + 1].split("\n"):
        found = FENCE.match(line)
        if found and not fence:
            fence = found[1]
        elif fence and line.strip().startswith(fence) and not line.strip().strip(fence[0]):
            fence = ""
    return bool(fence)


def newline(text: str, first: int, last: int) -> Edit | None:
    """Enter goes on with a list, quote or table; on an empty item it ends it.
    None where a plain line break is right."""
    start = text.rfind("\n", 0, first) + 1
    end = text.find("\n", last)
    end = len(text) if end < 0 else end
    line = text[start:end]
    if in_code(text, first):
        return None
    if TABLE.match(line) and first == last and not text[last:end].strip():
        cells = line.count("|") - line.count("\\|") - 1
        if not line.replace("|", "").strip():
            return Edit(start, end, "", start, start)
        return Edit(end, end, "\n|" + "  |" * cells, end + 3, end + 3)
    quoted = QUOTE.match(line)
    head = quoted.end() if quoted else 0
    found = LINE.match(line[head:])
    sign = next((found[k] for k in ("box", "bullet", "number") if found[k]), "")
    size = head + found.end()
    if not (sign or quoted) or first - start < size:
        return None
    if not line[size:].strip():
        return Edit(start, end, "", start, start)
    if found["box"]:
        sign = "☐ " if sign[0] in "☐☑" else f"{sign[0]} [ ] "
    elif found["number"]:
        sign = f"{int(sign[:-2]) + 1}{sign[-2:]}"
    return insert(text, first, last, "\n" + line[:head] + found["indent"] + sign)


def is_done(line: str) -> bool:
    found = BOX.match(line)
    return bool(found) and (found["sign"] == "☑" or (found["state"] or "") in ("x", "X"))


def ticked(line: str) -> str:
    """The line with its box ticked, or unticked."""
    found = BOX.match(line)
    if not found:
        return line
    if found["sign"]:
        at = found.start("sign")
        return line[:at] + ("☐" if found["sign"] == "☑" else "☑") + line[at + 1:]
    at = found.start("state")
    return line[:at] + ("x" if found["state"] == " " else " ") + line[at + 1:]


def tick(text: str, number: int) -> Edit | None:
    """Tick or untick the box of line `number`."""
    lines = text.split("\n")
    if not 0 <= number < len(lines) or not BOX.match(lines[number]):
        return None
    start = sum(len(line) + 1 for line in lines[:number])
    new = ticked(lines[number])
    return Edit(start, start + len(new), new, start, start)


def change(text: str, action: str, first: int, last: int, extra: str = "") -> Edit | None:
    """The edit behind one tool, None if it does not apply here."""
    tools = {
        "bold": lambda: mark(text, first, last, "**"),
        "italic": lambda: mark(text, first, last, "*"),
        "strike": lambda: mark(text, first, last, "~~"),
        "code": lambda: mark(text, first, last, "`"),
        "codeblock": lambda: code(text, first, last),
        "link": lambda: link(text, first, last, extra.strip()),
        "bullets": lambda: listed(text, first, last, "bullet"),
        "numbers": lambda: listed(text, first, last, "number"),
        "boxes": lambda: listed(text, first, last, "box"),
        "indent": lambda: indent(text, first, last),
        "outdent": lambda: indent(text, first, last, back=True),
        "heading": lambda: heading(text, first, last),
        "quote": lambda: quote(text, first, last),
        "rule": lambda: rule(text, first, last),
        "table": lambda: table(text, first, last, extra),
        "insert": lambda: insert(text, first, last, extra),
        "newline": lambda: newline(text, first, last),
        "tick": lambda: tick(text, int(extra)),
    }
    return tools[action]() if action in tools else None


# -- the reading view ----------------------------------------------------------

_PICTURE = re.compile(r"!\[([^\]]*)\]\(:/([0-9a-f]{32})[^)]*\)")
_PICTURE_TAG = re.compile(r"<img\b[^>]*\bsrc=[\"']?:/([0-9a-f]{32})[^>]*>", re.IGNORECASE)
_INNER_LINK = re.compile(r"\]\(:/([0-9a-f]{32})[^)]*\)")
_BRIGHT = re.compile(r"==(?=\S)(.+?)(?<=\S)==")
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
_CODE_SPAN = re.compile(r"(`+[^`]*`+)")


def _inline(line: str, pictures: str) -> str:
    """Joplin's own addresses and signs in ones Qt can show, outside of code."""
    parts = _CODE_SPAN.split(line)
    for i in range(0, len(parts), 2):
        part = _PICTURE.sub(lambda m: f"![{m[1]}]({pictures.format(id=m[2])})", parts[i])
        part = _PICTURE_TAG.sub(lambda m: f"![]({pictures.format(id=m[1])})", part)
        # Qt drops a picture without a text.
        part = part.replace("![](", "![picture](")
        part = _INNER_LINK.sub(r"](joplin:\1)", part)
        parts[i] = _BRIGHT.sub(r"**\1**", part)
    return "".join(parts)


def _single(line: str) -> bool:
    return bool(RULE.match(line) or HEADING.match(line))


def _flows(line: str, following: str) -> bool:
    """Whether the next line goes on in the same paragraph."""
    if not following.strip() or _single(following):
        return False
    if any(sign.match(following) for sign in (FENCE, BOX, TABLE, _ITEM)):
        return False
    return following.lstrip().startswith(">") == line.lstrip().startswith(">")


def rendered(body: str, pictures: str) -> str:
    """The note as Markdown for Qt. Every line break counts, as in Joplin, and
    boxes are links (`check:<line>`), so a tap can tick them. `pictures` is
    the address of a picture, with `{id}` in it."""
    out: list[str] = []
    fence = ""
    before = ""                                 # the kind of the line before
    lines = body.split("\n")
    for number, line in enumerate(lines):
        found = FENCE.match(line)
        if fence:
            out.append(line)
            if found and line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence, before = "", ""
            continue
        if found:
            fence = found[1]
            out.append(line)
            continue
        box = BOX.match(line)
        kind = "box" if box else "table" if TABLE.match(line) else "text" if line.strip() else ""
        # A list or paragraph would take the first box in as its own text, and
        # the other way round.
        if before and kind and "box" in (kind, before) and kind != before:
            out.append("")
        before = kind
        if box:
            done = is_done(line)
            words = _inline(line[box.end():], pictures)
            if done and words.strip() and "~~" not in words:
                words = f"~~{words.strip()}~~"
            depth = len(box["indent"].expandtabs(4))
            out.append("&nbsp;" * depth * 2 + f"[{'☑' if done else '☐'}](check:{number})&nbsp; {words}  ")
        elif kind == "text":
            words = _inline(line, pictures)
            following = lines[number + 1] if number + 1 < len(lines) else ""
            if not _single(line) and _flows(line, following):
                words += "\u2028"               # a break inside the paragraph
            out.append(words)
        else:
            out.append(_inline(line, pictures))
    return "\n".join(out)


def plain(body: str) -> str:
    """The words of a note without their signs, for the list."""
    text = re.sub(r"(?m)^\s*(?:```|~~~).*$", " ", body)
    text = re.sub(r"(?m)^\s*\|?(?:\s*:?-{3,}:?\s*\|?)+\s*$", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?m)^\s*(?:> ?)*(?:#{1,6} +|[-*+] (?:\[ \] )?)?", "", text)
    text = re.sub(r"(?m)^\[[xX]\] ", "☑ ", text)
    text = re.sub(r"\*\*|__|~~|==|`|\|", " ", text)
    text = re.sub(r"(?<!\w)\*(\S(?:[^*]*\S)?)\*(?!\w)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" (?=[.,;:!?)])", "", text)


# -- positions ---------------------------------------------------------------------

def wide(text: str) -> str:
    """One character per UTF-16 unit, which is how Qt counts: an emoji is two."""
    if text.isascii() or all(ord(c) < 0x10000 for c in text):
        return text
    return "".join(map(chr, array("H", text.encode("utf-16-le", "surrogatepass"))))


def narrow(text: str) -> str:
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
