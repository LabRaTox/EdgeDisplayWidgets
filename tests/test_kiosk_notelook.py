"""The look of a note while it is edited, on a real Qt document: a tap is one
step to undo, and the look never changes the text. Skipped without PySide6."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shell" / "qml_kiosk"))

import notelook
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication, QTextCharFormat, QTextDocument


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QGuiApplication([])


class Holder(notelook.QObject):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.document = QTextDocument()
        self.document.setPlainText(text)

    def textDocument(self):
        return self.document


def test_one_tap_is_one_step_to_undo_and_emoji_do_not_shift_it(app):
    holder, tool = Holder("😀😀 word"), notelook.NoteText()
    assert tool.edit(holder, "bold", 5, 9, "") == [7, 11]
    assert holder.document.toPlainText() == "😀😀 **word**"
    holder.document.undo()
    assert holder.document.toPlainText() == "😀😀 word"
    assert tool.edit(holder, "newline", 2, 2, "") == [] == tool.edit(holder, "nonsense", 0, 0, "")


def test_the_reading_view_has_the_themes_look(app):
    look = {"fg": "#ffffff", "muted": "#888888", "accent": "#00ff00", "mono": "monospace", "font": "sans-serif", "size": 20}
    html = notelook.NoteText().reading("# Big\n☐ a\n[b](https://b.c)\n![](:/" + "a" * 32 + ")", "http://h/{id}", look)
    assert 'href="check:1"' in html and "color:#00ff00" in html
    assert '<img src="http://h/' + "a" * 32 in html and "font-size:31px" in html
    assert "text-decoration:none" in html


def test_the_look_leaves_the_text_alone(app):
    text = "# Big\n- [x] done\n😀 **bold *both* `code`** [a](https://b.c)\n```\n# not big\n```\nplain_text_here"
    holder, tool = Holder(text), notelook.NoteText()
    tool.style(holder, {"fg": "#ffffff", "muted": "#888888", "accent": "#00ff00", "mono": "monospace", "size": 20})
    assert holder.document.toPlainText() == text and not holder.document.isUndoAvailable()

    def at(line, column):
        for part in holder.document.findBlockByNumber(line).layout().formats():
            if part.start <= column < part.start + part.length:
                return QTextCharFormat(part.format)
        return None

    assert at(0, 3).fontWeight() == 700 and at(0, 3).property(notelook.QTextFormat.Property.FontPixelSize) == 31
    assert at(1, 8).fontStrikeOut()
    assert at(2, 6).fontWeight() == 700 and at(2, 12).fontItalic() and at(2, 12).fontWeight() == 700
    assert at(4, 3).fontWeight() != 700
    assert at(6, 7) is None                     # the _ in a name are no signs


def test_a_text_field_from_qml_brings_its_document():
    """In a process of its own: another import of QtQuick would hide the fault."""
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from PySide6.QtGui import QGuiApplication
from PySide6.QtCore import QObject, QUrl
app = QGuiApplication([])
import notelook
from PySide6.QtQml import QQmlApplicationEngine
engine = QQmlApplicationEngine()
note = notelook.NoteText()
engine.rootContext().setContextProperty("noteText", note)
engine.loadData(b'import QtQuick\\nTextEdit { text: "**a**"; Component.onCompleted: noteText.style(textDocument, {"size": 20}) }', QUrl())
assert engine.rootObjects()
"""
    folder = Path(__file__).resolve().parents[1] / "shell" / "qml_kiosk"
    done = subprocess.run([sys.executable, "-c", code, str(folder)], capture_output=True, text=True, timeout=30,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0 and "Error" not in done.stderr, done.stderr
