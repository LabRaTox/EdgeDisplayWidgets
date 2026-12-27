"""How a note looks while it is edited in the notes widget, and `bridge.noteText`.

The text keeps its Markdown signs (see `notetext.py`); the highlighter shows
what they mean, bold as bold and a heading as one, and turns them pale. It
only touches the look: neither the text nor the list of steps to undo.
"""

from __future__ import annotations

import re
from typing import Any

import notetext
from notetext import BOX, FENCE, HEADING, LINE, QUOTE, RULE, TABLE, is_done, narrow, wide
from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import (
    QColor,
    QFont,
    QSyntaxHighlighter,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtQuick import QQuickTextDocument  # noqa: F401  without it QML hands over a bare QObject

_SPANS = [
    ("code", re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)")),
    ("link", re.compile(r"!?\[([^\]]*)\]\(([^)\s]*)[^)]*\)")),
    ("url", re.compile(r"\bhttps?://[^\s<>)\]]+")),
    ("bold", re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")),
    ("italic", re.compile(r"(?<![*\w])(\*)(?![*\s])((?:[^*]|\*\*)+?)(?<![\s*])\*(?!\*)|(?<![_\w])(_)(?![_\s])([^_]+?)(?<!\s)_(?![_\w])")),
    ("strike", re.compile(r"(~~)(?=\S)(.+?)(?<=\S)~~")),
    ("bright", re.compile(r"(==)(?=\S)(.+?)(?<=\S)==")),
]
_HEADING_SIZE = (1.55, 1.35, 1.18, 1.08, 1.0, 1.0)


class Highlighter(QSyntaxHighlighter):
    """Shows bold as bold and a heading as one, and keeps their signs, pale."""

    def __init__(self, document: Any) -> None:
        super().__init__(document)
        self.look: dict[str, Any] = {}

    def set_look(self, look: dict[str, Any]) -> None:
        if look != self.look:
            self.look = look
            self.rehighlight()

    def _colour(self, name: str, alpha: float = 1.0) -> QColor:
        colour = QColor(self.look.get(name) or "#888888")
        colour.setAlphaF(colour.alphaF() * alpha)
        return colour

    def _over(self, start: int, end: int, change: Any) -> None:
        """Add to what the characters already have."""
        for at in range(start, end):
            form = QTextCharFormat(self.format(at))
            change(form)
            self.setFormat(at, 1, form)

    def highlightBlock(self, text: str) -> None:
        if not self.look:
            return
        self.setCurrentBlockState(0)
        # Positions here count UTF-16 units, like everything in Qt's documents.
        text = wide(text)
        size = len(text)
        pale = QTextCharFormat()
        pale.setForeground(self._colour("muted", 0.7))
        signs = QTextCharFormat()
        signs.setForeground(self._colour("accent"))
        mono = QTextCharFormat()
        mono.setFontFamilies(_families(self.look.get("mono")))

        fence = FENCE.match(text)
        if self.previousBlockState() == 1 or fence:
            inside = self.previousBlockState() == 1
            self.setCurrentBlockState(0 if inside and fence else 1)
            mono.setForeground(pale.foreground() if fence else self._colour("fg"))
            self.setFormat(0, size, mono)
            return
        if RULE.match(text):
            self.setFormat(0, size, pale)
            return
        if TABLE.match(text):
            self.setFormat(0, size, mono)
            for at, sign in enumerate(text):
                if sign == "|" or not text.strip("|-: \t"):
                    self._over(at, at + 1, lambda f: f.setForeground(pale.foreground()))

        start = 0
        quoted = QUOTE.match(text)
        if quoted:
            start = quoted.end()
            words = QTextCharFormat()
            words.setForeground(self._colour("muted"))
            words.setFontItalic(True)
            self.setFormat(0, size, words)
            self.setFormat(0, start, signs)
        title = HEADING.match(text)
        box = BOX.match(text[start:])
        item = LINE.match(text[start:])
        if title:
            big = QTextCharFormat()
            big.setFontWeight(QFont.Weight.Bold)
            big.setProperty(QTextFormat.Property.FontPixelSize,
                            round(float(self.look.get("size") or 17) * _HEADING_SIZE[len(title[1]) - 1]))
            self.setFormat(0, size, big)
            self._over(0, title.end(), lambda f: f.setForeground(pale.foreground()))
        elif box:
            if is_done(text[start:]):
                done = QTextCharFormat()
                done.setForeground(self._colour("muted"))
                done.setFontStrikeOut(True)
                self.setFormat(start + box.end(), size - start - box.end(), done)
            self.setFormat(start, box.end(), signs)
        elif item and item.end() > len(item["indent"]):
            self.setFormat(start, item.end(), signs)
        self._spans(text, mono, pale)

    def _spans(self, text: str, mono: QTextCharFormat, pale: QTextCharFormat) -> None:
        taken = [False] * len(text)
        for kind, pattern in _SPANS:
            for found in pattern.finditer(text):
                first, last = found.span()
                # Bold may hold code or a link, but not begin inside one.
                if any(taken[first:last]) and (kind in ("code", "link", "url") or taken[first] or taken[last - 1]):
                    continue
                sign = len(found[1] or found[3]) if kind == "italic" else len(found[1]) if kind not in ("link", "url") else 0
                self._span(kind, found, first, last, sign, mono, pale)
                if kind in ("code", "url"):
                    taken[first:last] = [True] * (last - first)
                elif kind == "link":
                    taken[found.end(1):last] = [True] * (last - found.end(1))

    def _span(self, kind: str, found: re.Match, first: int, last: int, sign: int,
              mono: QTextCharFormat, pale: QTextCharFormat) -> None:
        dim = lambda f: f.setForeground(pale.foreground())  # noqa: E731
        if kind == "link":
            self._over(first, last, dim)
            self._over(found.start(1), found.end(1), self._as_link)
            return
        if kind == "url":
            self._over(first, last, self._as_link)
            return

        def change(form: QTextCharFormat) -> None:
            if kind == "code":
                form.setFontFamilies(mono.fontFamilies())
                form.setBackground(self._colour("fg", 0.1))
            elif kind == "bold":
                form.setFontWeight(QFont.Weight.Bold)
            elif kind == "italic":
                form.setFontItalic(True)
            elif kind == "strike":
                form.setFontStrikeOut(True)
            else:
                form.setBackground(self._colour("accent", 0.3))

        self._over(first + sign, last - sign, change)
        self._over(first, first + sign, dim)
        self._over(last - sign, last, dim)

    def _as_link(self, form: QTextCharFormat) -> None:
        form.setForeground(self._colour("accent"))
        form.setFontUnderline(True)


def _families(value: Any) -> list[str]:
    return [name.strip(" \"'") for name in str(value or "monospace").split(",")]


def page(markdown: str, look: dict[str, Any]) -> str:
    """Qt reads the Markdown; spacing, links and code get their look here, as
    a Markdown text in QML can have none and shows no pictures."""
    size = float(look.get("size") or 17)
    muted, accent, fg = (QColor(look.get(name) or "#888888") for name in ("muted", "accent", "fg"))
    document = QTextDocument()
    font = QFont(_families(look.get("font")))
    font.setPixelSize(round(size))
    document.setDefaultFont(font)
    document.setMarkdown(markdown)
    shade = QColor(fg)
    shade.setAlphaF(0.08)
    block = document.begin()
    while block.isValid():
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        form = block.blockFormat()
        code = form.hasProperty(QTextFormat.Property.BlockCodeFence) or form.hasProperty(QTextFormat.Property.BlockCodeLanguage)
        words = QTextCharFormat()
        if form.headingLevel():
            level = form.headingLevel()
            form.setTopMargin(size * (0.5 if block.blockNumber() == 0 else 1.0))
            form.setBottomMargin(size * 0.4)
            words.setFontWeight(QFont.Weight.Bold)
            words.setProperty(QTextFormat.Property.FontPixelSize, round(size * _HEADING_SIZE[level - 1]))
            _own_size(block)
        elif code:
            form.setBackground(shade)
            form.setTopMargin(0)
            form.setBottomMargin(0)
            words.setFontFamilies(_families(look.get("mono")))
        elif cursor.currentTable() is not None:
            table = cursor.currentTable().format()
            table.setBorderBrush(muted)
            table.setCellPadding(size * 0.35)
            table.setBottomMargin(size * 0.7)
            cursor.currentTable().setFormat(table)
        else:
            form.setTopMargin(0)
            box = not block.begin().atEnd() and block.begin().fragment().charFormat().anchorHref().startswith("check:")
            form.setBottomMargin(size * (0.2 if block.textList() and block.next().textList() else 0.3 if box else 0.7))
        if form.hasProperty(QTextFormat.Property.BlockQuoteLevel):
            form.setLeftMargin(size)
            form.setRightMargin(0)
            form.setBackground(shade)
            words.setForeground(muted)
            words.setFontItalic(True)
        cursor.setBlockFormat(form)
        cursor.mergeCharFormat(words)
        block = block.next()
    _links(document, accent, round(size * 1.3))
    # The line break in the Markdown source counts as a space.
    html = document.toHtml().replace("<br /> ", "<br />")
    return re.sub(r'(<a href="check:\d+"><span style=")', r"\1 text-decoration:none;", html)


def _own_size(block: QTextBlock) -> None:
    """Qt's relative size of a heading would win over ours."""
    found = []
    parts = block.begin()
    while not parts.atEnd():
        found.append((parts.fragment().position(), parts.fragment().length(), parts.fragment().charFormat()))
        parts += 1
    for start, length, form in found:
        cursor = QTextCursor(block)
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        form.clearProperty(QTextFormat.Property.FontSizeAdjustment)
        cursor.setCharFormat(form)


def _links(document: QTextDocument, colour: QColor, box_size: int) -> None:
    """In the theme's colour; a box is a link too, but does not look like one."""
    found = []
    block = document.begin()
    while block.isValid():
        parts = block.begin()
        while not parts.atEnd():
            part = parts.fragment()
            if part.charFormat().isAnchor():
                found.append((part.position(), part.length(), part.charFormat().anchorHref()))
            parts += 1
        block = block.next()
    for start, length, address in found:
        cursor = QTextCursor(document)
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        form = QTextCharFormat()
        form.setForeground(colour)
        if address.startswith("check:"):
            form.setProperty(QTextFormat.Property.FontPixelSize, box_size)     # to hit with a finger
        cursor.mergeCharFormat(form)


class NoteText(QObject):
    """`bridge.noteText`: works on the document of a TextEdit."""

    @Slot(QObject, "QVariantMap")
    def style(self, holder: QObject, look: dict[str, Any]) -> None:
        document = holder.textDocument()
        found = document.findChild(Highlighter) or Highlighter(document)
        found.set_look(dict(look))

    @Slot(QObject, str, int, int, str, result="QVariantList")
    def edit(self, holder: QObject, action: str, first: int, last: int, extra: str) -> list[int]:
        """Carry out one tool; the new selection, or nothing if it did not apply."""
        document = holder.textDocument()
        text = wide(document.toRawText().replace("\u2029", "\n").replace("\u2028", "\n"))
        first, last = sorted((max(0, min(first, len(text))), max(0, min(last, len(text)))))
        change = notetext.change(text, action, first, last, wide(extra))
        if change is None:
            return []
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        cursor.setPosition(change.start)
        cursor.setPosition(change.end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(narrow(change.text))
        cursor.endEditBlock()
        return [change.first, change.last]

    @Slot(str, str, "QVariantMap", result=str)
    def reading(self, body: str, pictures: str, look: dict[str, Any]) -> str:
        """The note for the reading view, as rich text in the theme's look."""
        return page(notetext.rendered(body, pictures), dict(look))

    @Slot(str, result=str)
    def plain(self, body: str) -> str:
        return notetext.plain(body[:600])
