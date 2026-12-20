"""Where a page's tracks sit: the CSS grid template turned into pixels.

The config describes a page the way the settings window draws it, as a CSS
track list (`32px 1fr 1fr`). QML's GridLayout cannot express that: it shares
space by the items' own sizes, not by `fr`, and it has no fixed column width.
So the kiosk places the tiles itself, from the offsets worked out here.

Kept apart from the bridge for the same reason as views.py: it is arithmetic,
not Qt, and testable without a Qt application.
"""

from __future__ import annotations

import re

#: A number as CSS writes it: `2`, `2.5`, and also `.5` with no leading zero.
_NUM = r"(\d*\.?\d+)"
_PX = re.compile(_NUM + r"px")
_FR = re.compile(_NUM + r"fr")
_MINMAX = re.compile(r"minmax\([^,]+,\s*" + _NUM + r"fr\)")
#: One track: a `minmax(...)` as a whole, spaces inside it included, or else
#: a run of non-space characters. A plain split would cut `minmax(0, 1fr)` in
#: two and count it as two tracks.
_TOKEN = re.compile(r"minmax\([^)]*\)|\S+")
#: A `repeat(n, tracks)` call, expanded into n copies of its tracks before the
#: tokens are read. The settings window counts `repeat(3, 1fr)` as three
#: tracks, so the kiosk has to as well.
_REPEAT = re.compile(r"repeat\(\s*(\d+)\s*,\s*((?:[^()]|\([^()]*\))*)\)")


def tracks(template: str) -> list[dict]:
    """A CSS grid template as fixed sizes and stretch factors.

    `32px 1fr 2fr` becomes one fixed track of 32 pixels and two sharing the
    rest one to two. `minmax(0, 1fr)` counts as its `fr` part, `repeat(3, 1fr)`
    as three tracks. Anything unrecognised falls back to an equal share.
    """
    template = _REPEAT.sub(lambda m: " ".join([m.group(2).strip()] * int(m.group(1))), template)
    out = []
    for token in _TOKEN.findall(template):
        px = _PX.fullmatch(token)
        fr = _FR.fullmatch(token)
        minmax = _MINMAX.fullmatch(token)
        if px:
            out.append({"fixed": float(px.group(1)), "stretch": 0.0})
        elif fr:
            out.append({"fixed": 0.0, "stretch": float(fr.group(1))})
        elif minmax:
            out.append({"fixed": 0.0, "stretch": float(minmax.group(1))})
        else:
            out.append({"fixed": 0.0, "stretch": 1.0})
    return out or [{"fixed": 0.0, "stretch": 1.0}]


def spans(track_list: list[dict], total: float, gap: float) -> list[list[float]]:
    """Start and size of every track along one axis, in pixels.

    Fixed tracks get their size, the gaps come off next, and whatever is left
    is shared by the stretch factors. When the fixed tracks alone do not fit,
    the stretching ones get nothing rather than a negative size.
    """
    if not track_list:
        return []
    fixed = sum(t["fixed"] for t in track_list)
    stretch = sum(t["stretch"] for t in track_list)
    free = max(0.0, total - gap * (len(track_list) - 1) - fixed)
    out = []
    start = 0.0
    for t in track_list:
        size = t["fixed"] + (free * t["stretch"] / stretch if stretch > 0 else 0.0)
        out.append([start, size])
        start += size + gap
    return out


# ---------------------------------------------------------- a pinned strip
#
# A pinned strip stays where it is while the pages swipe past: a heartbeat
# strip down the left, say, shown on every page. It is a placement like any
# other on the page it was designed on, marked `pinned: true`, and it only
# pins from a space that runs along a whole edge of that page: the full left
# or right column, or the full top or bottom row. Its page keeps looking
# exactly as designed; every other page is laid out in what the strip leaves.
# Without a pinned strip nothing here changes a page.

EDGES = ("left", "right", "top", "bottom")


def pin_edge(widget: dict, columns: int, rows: int) -> str | None:
    """The edge a placement runs along in full, or None.

    A space covering the whole page runs along every edge and so along none.
    The settings window applies the same rule (`pinEdge` in gridTracks.ts).
    """
    first_col, last_col = widget["col"], widget["col"] + widget["colspan"] - 1
    first_row, last_row = widget["row"], widget["row"] + widget["rowspan"] - 1
    full_height = first_row == 1 and last_row >= rows
    full_width = first_col == 1 and last_col >= columns
    if full_height and full_width:
        return None
    if full_height:
        if first_col == 1:
            return "left"
        if last_col >= columns:
            return "right"
    if full_width:
        if first_row == 1:
            return "top"
        if last_row >= rows:
            return "bottom"
    return None


def split_pin(pages: list[dict]) -> tuple[list[dict], dict | None]:
    """The pages with the pinned strip taken out, and the strip.

    The first placement marked `pinned` that sits on a whole edge is the
    strip; any other marked one stays where it is, as an ordinary tile. Its
    page loses the tracks it covered, and the placements after them move up
    or left, so that page is drawn exactly as before in the narrower room.

    The strip comes back as its placement, its edge, and the tracks of its
    page along the axis it is measured on (columns for left and right), with
    the ones it covers: enough to work out its thickness for any window size.
    Without one, the pages come back untouched.
    """
    for p, page in enumerate(pages):
        columns, rows = len(page["columns"]), len(page["rows"])
        for w, widget in enumerate(page["widgets"]):
            if not widget.get("pinned") or not widget.get("id"):
                continue
            edge = pin_edge(widget, columns, rows)
            if edge is None:
                continue
            across = edge in ("left", "right")
            axis = "columns" if across else "rows"
            start, span = ("col", "colspan") if across else ("row", "rowspan")
            first = widget[start] - 1
            count = min(widget[span], len(page[axis]) - first)
            pin = {
                "widget": widget,
                "edge": edge,
                "page": p,
                "tracks": page[axis],
                "first": first,
                "count": count,
            }
            rest = page[axis][:first] + page[axis][first + count:]
            others = []
            for i, other in enumerate(page["widgets"]):
                if i == w:
                    continue
                moved = dict(other)
                if first == 0:
                    # A space overlapping the strip (the designer does not
                    # make those) keeps what is left of it.
                    begin = moved[start] - count
                    moved[span] = max(1, moved[span] + min(0, begin - 1))
                    moved[start] = max(1, begin)
                others.append(moved)
            home = dict(page, widgets=others, **{axis: rest})
            return [home if i == p else pg for i, pg in enumerate(pages)], pin
    return pages, None


def pin_thickness(pin: dict, total: float, gap: float) -> float:
    """How wide (left, right) or tall (top, bottom) the strip is, in pixels.

    Measured on its own page's tracks across the whole `total`, so it is the
    size its space had there before the strip was taken out.
    """
    laid = spans(pin["tracks"], total, gap)
    if not laid:
        return 0.0
    first = laid[pin["first"]]
    last = laid[pin["first"] + pin["count"] - 1]
    return last[0] + last[1] - first[0]
