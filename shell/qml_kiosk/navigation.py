"""Which page a navigation request leads to.

Requests come from three places: a global shortcut (through the backend, as
an `{"event": "page"}` frame), a widget such as the page menu, and anything
that calls `POST /api/kiosk/page`. All of them name one of these actions.
"""

from __future__ import annotations

#: next and previous wrap around, so one key walks through all pages.
ACTIONS = ("next", "previous", "first", "show")


def target(action: str, current: int, count: int, index: object = None) -> int | None:
    """The page index to go to, or None when there is nothing to do.

    `index` is only read for `show` and counts from 0. An index outside the
    pages, or an unknown action, changes nothing rather than guessing.
    """
    if count <= 0 or action not in ACTIONS:
        return None
    current = min(max(current, 0), count - 1)
    if action == "next":
        return (current + 1) % count
    if action == "previous":
        return (current - 1) % count
    if action == "first":
        return 0
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < count:
        return None
    return index


def start_page(pages: list[dict], page_id: object) -> int:
    """The index of the page with this id, or 0 when it is gone or unset."""
    for index, page in enumerate(pages):
        if page_id and page["id"] == page_id:
            return index
    return 0
