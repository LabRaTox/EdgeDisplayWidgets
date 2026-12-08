"""Tests for the kiosk's page grid: CSS track list to pixel offsets."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shell" / "qml_kiosk"))

from grid import pin_edge, pin_thickness, spans, split_pin, tracks  # noqa: E402


def test_template_becomes_fixed_and_stretch():
    assert tracks("32px 1fr 2fr minmax(0, 3fr)") == [
        {"fixed": 32.0, "stretch": 0.0},
        {"fixed": 0.0, "stretch": 1.0},
        {"fixed": 0.0, "stretch": 2.0},
        {"fixed": 0.0, "stretch": 3.0},
    ]


def test_minmax_with_a_space_is_one_track():
    # The shipped config writes it this way.
    template = "minmax(0, 1.66fr) minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.66fr)"
    assert [t["stretch"] for t in tracks(template)] == [1.66, 1.0, 1.0, 1.66]


def test_unknown_token_is_an_equal_share():
    assert tracks("auto") == [{"fixed": 0.0, "stretch": 1.0}]


def test_empty_template_is_one_track():
    assert tracks("") == [{"fixed": 0.0, "stretch": 1.0}]


def test_fr_tracks_share_by_ratio():
    # 310 wide, one 10 pixel gap: 300 left for 1fr + 2fr.
    assert spans(tracks("1fr 2fr"), 310, 10) == [[0.0, 100.0], [110.0, 200.0]]


def test_fixed_track_keeps_its_size():
    # The row layout of the default page: `32px 1fr 1fr`.
    assert spans(tracks("32px 1fr 1fr"), 720, 8) == [
        [0.0, 32.0], [40.0, 336.0], [384.0, 336.0],
    ]


def test_fixed_column_keeps_its_size():
    assert spans(tracks("200px 1fr"), 1000, 0) == [[0.0, 200.0], [200.0, 800.0]]


def test_tracks_fill_the_total_exactly():
    result = spans(tracks("1fr 1fr 1fr"), 1000, 12)
    start, size = result[-1]
    assert start + size == pytest.approx(1000)


def test_overfull_fixed_tracks_leave_nothing_negative():
    result = spans(tracks("600px 1fr 600px"), 1000, 0)
    assert result[1] == [600.0, 0.0]
    assert all(size >= 0 for _, size in result)


def test_fraction_without_leading_zero():
    # CSS reads `.5fr` as half a share. The kiosk used to miss it and fall
    # back to a whole one, so the display and the settings window disagreed.
    assert tracks(".5fr 1fr minmax(0, .25fr) .5px") == [
        {"fixed": 0.0, "stretch": 0.5},
        {"fixed": 0.0, "stretch": 1.0},
        {"fixed": 0.0, "stretch": 0.25},
        {"fixed": 0.5, "stretch": 0.0},
    ]


def test_repeat_is_written_out():
    assert tracks("repeat(3, 1fr)") == [{"fixed": 0.0, "stretch": 1.0}] * 3
    assert [t["stretch"] for t in tracks("32px repeat(2, minmax(0, 2fr)) 1fr")] == [
        0.0, 2.0, 2.0, 1.0,
    ]


# ---------------------------------------------------------- a pinned strip


def place(id, col, row, colspan=1, rowspan=1, **extra):
    return {"id": id, "col": col, "row": row, "colspan": colspan, "rowspan": rowspan,
            "variant": "", "options": {}, **extra}


def page(columns, rows, widgets):
    return {"id": "p", "title": "p", "columns": tracks(columns), "rows": tracks(rows), "widgets": widgets}


@pytest.mark.parametrize("widget, edge", [
    (place("a", 1, 1, 1, 4), "left"),
    (place("a", 1, 1, 2, 4), "left"),           # two columns thick
    (place("a", 5, 1, 1, 4), "right"),
    (place("a", 1, 1, 5, 1), "top"),
    (place("a", 1, 4, 5, 1), "bottom"),
    (place("a", 1, 1, 1, 3), None),             # not the full height
    (place("a", 2, 1, 1, 4), None),             # full height, but inside
    (place("a", 1, 2, 5, 1), None),             # full width, but inside
    (place("a", 1, 1, 5, 4), None),             # the whole page
])
def test_pin_edge(widget, edge):
    assert pin_edge(widget, 5, 4) == edge


def test_a_thin_left_strip_pins_and_its_page_keeps_its_look():
    # A page with a thin heartbeat column on the left, as the designer makes one.
    cols = "0.2fr 2.15fr 1.75fr 3.34fr 0.36fr"
    home = page(cols, "1fr 1fr 1fr 1fr", [
        place("heartbeat", 1, 1, 1, 4, pinned=True),
        place("media", 2, 1, 1, 4),
        place("cpu", 3, 1),
        place("weather", 5, 1, 1, 4),
    ])
    other = page("1fr 1fr", "1fr", [place("ram", 1, 1)])
    pages, pin = split_pin([home, other])
    assert pin["edge"] == "left" and pin["page"] == 0
    assert pin["widget"]["id"] == "heartbeat"
    assert pages[1] is other
    assert [w["id"] for w in pages[0]["widgets"]] == ["media", "cpu", "weather"]
    assert [(w["col"], w["colspan"]) for w in pages[0]["widgets"]] == [(1, 1), (2, 1), (4, 1)]
    assert len(pages[0]["columns"]) == 4

    # On the panel (2560 wide, 12 margin and gap) the page without the strip,
    # laid out right of it, puts every tile where the full page had it.
    gap, total = 12, 2560 - 24
    thick = pin_thickness(pin, total, gap)
    full = spans(home["columns"], total, gap)
    assert thick == pytest.approx(full[0][1])
    rest = spans(pages[0]["columns"], total - thick - gap, gap)
    for before, after in zip(full[1:], rest, strict=True):
        assert after[0] + thick + gap == pytest.approx(before[0])
        assert after[1] == pytest.approx(before[1])


def test_right_and_bottom_strips_drop_the_last_tracks():
    pages, pin = split_pin([page("1fr 1fr 64px", "1fr 1fr", [
        place("x", 1, 1), place("hb", 3, 1, 1, 2, pinned=True)])])
    assert pin["edge"] == "right" and pin_thickness(pin, 1000, 10) == 64
    assert len(pages[0]["columns"]) == 2 and pages[0]["widgets"][0]["col"] == 1

    pages, pin = split_pin([page("1fr", "1fr 1fr 40px", [
        place("x", 1, 1), place("hb", 1, 3, 1, 1, pinned=True)])])
    assert pin["edge"] == "bottom" and len(pages[0]["rows"]) == 2


def test_a_top_strip_moves_the_rows_up():
    pages, pin = split_pin([page("1fr 1fr", "48px 1fr 1fr", [
        place("hb", 1, 1, 2, 1, pinned=True), place("x", 1, 2), place("y", 2, 3)])])
    assert pin["edge"] == "top"
    assert [(w["row"], w["rowspan"]) for w in pages[0]["widgets"]] == [(1, 1), (2, 1)]


def test_only_the_first_valid_pin_counts():
    inside = place("hb", 2, 1, 1, 1, pinned=True)          # not on an edge: an ordinary tile
    first = page("1fr 1fr 1fr", "1fr", [inside])
    second = page("1fr 1fr", "1fr", [place("a", 1, 1, pinned=True), place("b", 2, 1, pinned=True)])
    pages, pin = split_pin([first, second])
    assert pin["page"] == 1 and pin["widget"]["id"] == "a"
    assert pages[0] is first
    # The second marked one on that page stays, now in the only column left.
    assert [(w["id"], w["col"]) for w in pages[1]["widgets"]] == [("b", 1)]


def test_no_pin_and_empty_spaces():
    plain = [page("1fr", "1fr", [place("a", 1, 1)])]
    assert split_pin(plain) == (plain, None)
    blank = [page("1fr 1fr", "1fr", [place("", 1, 1, pinned=True)])]
    assert split_pin(blank)[1] is None
