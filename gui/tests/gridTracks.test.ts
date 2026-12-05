/**
 * The layout designer's grid arithmetic. Run with `npm test`.
 *
 * Node runs the TypeScript directly (type stripping), so these need neither a
 * build nor a test framework beyond `node:test`.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  clipOf,
  collides,
  firstFreeCell,
  formatTracks,
  insertTrack,
  insertTrackInPage,
  moveLine,
  movePage,
  parseTracks,
  pasteAt,
  pasteFree,
  pasteInto,
  removeTrackFromPage,
  slotForNewWidget,
  spaceAt,
  stepSpace,
  swapContents,
  trackAt,
  trackSpans,
} from "../src/lib/gridTracks.ts";
import type { Page } from "../src/types.ts";

const page = (columns: string, rows: string, widgets: Page["widgets"]): Page => ({
  id: "p",
  title: "p",
  grid: { columns, rows, areas: [] },
  widgets,
});
const at = (id: string, col: number, row: number, colspan = 1, rowspan = 1) => ({
  id,
  col,
  row,
  colspan,
  rowspan,
});

test("templates round-trip", () => {
  for (const template of [
    "0.2fr 3fr 2fr 2fr 0.6fr",
    "32px 1fr 1fr",
    "minmax(0, 1.66fr) minmax(0, 1fr)",
    "auto 1fr",
  ])
    assert.equal(formatTracks(parseTracks(template)), template);
});

test("repeat is written out and a bare fraction gets its zero", () => {
  assert.equal(formatTracks(parseTracks("repeat(3, 1fr)")), "1fr 1fr 1fr");
  assert.equal(formatTracks(parseTracks(".5fr 1fr")), "0.5fr 1fr");
  assert.equal(parseTracks("").length, 1);
});

test("spans match the kiosk", () => {
  // Same cases as tests/test_kiosk_grid.py.
  assert.deepEqual(trackSpans(parseTracks("1fr 2fr"), 310, 10), [
    [0, 100],
    [110, 200],
  ]);
  assert.deepEqual(trackSpans(parseTracks("32px 1fr 1fr"), 720, 8), [
    [0, 32],
    [40, 336],
    [384, 336],
  ]);
});

test("moving a line resizes only its two neighbours", () => {
  const tracks = parseTracks("1fr 1fr 1fr 1fr");
  const total = 1000;
  const before = trackSpans(tracks, total, 0);
  const after = trackSpans(moveLine(tracks, 2, 100, total, 0), total, 0);
  assert.equal(after[0][1], before[0][1]);
  assert.ok(Math.abs(after[1][1] - 350) < 1e-9);
  assert.ok(Math.abs(after[2][1] - 150) < 1e-9);
  assert.equal(after[3][1], before[3][1]);
});

test("a px neighbour stays in px and the other tracks keep their size", () => {
  const tracks = parseTracks("100px 1fr 1fr");
  const total = 1100;
  const moved = moveLine(tracks, 1, 50, total, 0);
  assert.equal(moved[0].kind, "px");
  const sizes = trackSpans(moved, total, 0).map(([, s]) => s);
  assert.ok(Math.abs(sizes[0] - 150) < 1e-9);
  assert.ok(Math.abs(sizes[1] - 450) < 1e-9);
  assert.ok(Math.abs(sizes[2] - 500) < 1e-9);
});

test("a line cannot squeeze a track below the minimum, and snaps to the middle", () => {
  const tracks = parseTracks("1fr 1fr");
  const squeezed = trackSpans(moveLine(tracks, 1, -10_000, 1000, 0), 1000, 0);
  assert.equal(squeezed[0][1], 24);
  const snapped = moveLine(parseTracks("1fr 3fr"), 1, 245, 1000, 0);
  assert.equal(formatTracks(snapped), "2fr 2fr");
});

test("outer edges do not move", () => {
  const tracks = parseTracks("1fr 1fr");
  assert.equal(moveLine(tracks, 0, 50, 1000, 0), tracks);
  assert.equal(moveLine(tracks, 2, 50, 1000, 0), tracks);
});

test("a new track is an average share and keeps minmax", () => {
  assert.equal(formatTracks(insertTrack(parseTracks("1fr 3fr"), 2)), "1fr 3fr 2fr");
  assert.equal(
    formatTracks(insertTrack(parseTracks("minmax(0, 1fr)"), 1)),
    "minmax(0, 1fr) minmax(0, 1fr)",
  );
});

test("inserting a track moves and widens the spaces", () => {
  const result = insertTrackInPage(
    page("1fr 1fr 1fr", "1fr", [at("a", 1, 1), at("b", 2, 1, 2), at("c", 3, 1)]),
    "columns",
    2,
  );
  assert.equal(result.grid.columns, "1fr 1fr 1fr 1fr");
  assert.deepEqual(
    result.widgets.map((w) => [w.col, w.colspan]),
    [
      [1, 1],
      [2, 3],
      [4, 1],
    ],
  );
});

test("removing a track shrinks spaces and drops empty ones", () => {
  const result = removeTrackFromPage(
    page("1fr 1fr 1fr", "1fr", [at("a", 1, 1, 2), at("", 2, 1), at("c", 3, 1)]),
    "columns",
    1,
  );
  assert.ok(result.ok);
  if (!result.ok) return;
  assert.equal(result.page.grid.columns, "1fr 1fr");
  assert.deepEqual(
    result.page.widgets.map((w) => [w.id, w.col, w.colspan]),
    [
      ["a", 1, 1],
      ["c", 2, 1],
    ],
  );
});

test("removing a track refuses to lose a widget, or the last track", () => {
  const blocked = removeTrackFromPage(page("1fr 1fr", "1fr", [at("cpu", 2, 1)]), "columns", 1);
  assert.equal(blocked.ok, false);
  if (!blocked.ok) assert.equal(blocked.reason, "occupied");
  const last = removeTrackFromPage(page("1fr", "1fr", []), "rows", 0);
  assert.deepEqual(last, { ok: false, reason: "last" });
});

test("collisions and free cells", () => {
  const widgets = [at("a", 1, 1, 2, 1), at("b", 1, 2)];
  assert.equal(collides(at("x", 2, 1), widgets), true);
  assert.equal(collides(at("x", 2, 1), widgets, 0), false);
  assert.deepEqual(firstFreeCell(widgets, 2, 2), { col: 2, row: 2, colspan: 1, rowspan: 1 });
  assert.equal(firstFreeCell([at("a", 1, 1, 2, 2)], 2, 2), null);
});

test("positions fall into the nearest track", () => {
  const spans = trackSpans(parseTracks("1fr 1fr"), 210, 10);
  assert.equal(trackAt(spans, 0), 0);
  assert.equal(trackAt(spans, 104), 0);
  assert.equal(trackAt(spans, 106), 1);
  assert.equal(trackAt(spans, 500), 1);
});

test("the space under a cell", () => {
  const widgets = [at("a", 1, 1, 2, 1), at("b", 1, 2)];
  assert.equal(spaceAt(widgets, { col: 2, row: 1 }), 0);
  assert.equal(spaceAt(widgets, { col: 2, row: 1 }, 0), null);
  assert.equal(spaceAt(widgets, { col: 2, row: 2 }), null);
});

test("swapping trades widgets and options, not places", () => {
  const before = page("1fr 1fr", "1fr", [
    { ...at("gpu", 1, 1), variant: "compact", options: { card: "card1" } },
    at("", 2, 1),
  ]);
  const after = swapContents(before, 0, 1);
  assert.deepEqual(after.widgets[0], { id: "", col: 1, row: 1, colspan: 1, rowspan: 1 });
  assert.deepEqual(after.widgets[1], {
    id: "gpu",
    variant: "compact",
    options: { card: "card1" },
    col: 2,
    row: 1,
    colspan: 1,
    rowspan: 1,
  });
  assert.equal(swapContents(before, 0, 0), before);
});

test("a new widget goes to the selected empty space, an empty one, or a free cell", () => {
  const widgets = [at("cpu", 1, 1), at("", 2, 1), at("", 1, 2)];
  assert.deepEqual(slotForNewWidget(widgets, 2, 2, 2), { index: 2 });
  assert.deepEqual(slotForNewWidget(widgets, 0, 2, 2), { index: 1 });
  assert.deepEqual(slotForNewWidget([at("cpu", 1, 1)], null, 2, 1), {
    cell: { col: 2, row: 1, colspan: 1, rowspan: 1 },
  });
  assert.equal(slotForNewWidget([at("cpu", 1, 1, 2, 1)], null, 2, 1), null);
});

test("arrow keys move into free cells, swap on a full page, and refuse the rest", () => {
  const full = page("1fr 1fr 1fr", "1fr 1fr", [
    at("cpu", 1, 1),
    at("gpu", 2, 1),
    at("clock", 3, 1, 1, 2),
    at("ram", 1, 2, 2, 1),
  ]);
  // A neighbour in the way: the widgets trade places, the selection follows.
  const swapped = stepSpace(full, 0, 1, 0, false, 3, 2)!;
  assert.equal(swapped.selected, 1);
  assert.deepEqual(swapped.page.widgets.map((w) => w.id), ["gpu", "cpu", "clock", "ram"]);
  // Downwards from cpu is ram, which spans two columns.
  assert.equal(stepSpace(full, 0, 0, 1, false, 3, 2)!.selected, 3);
  // Off the grid, and growing into a taken cell, are refused.
  assert.equal(stepSpace(full, 0, -1, 0, false, 3, 2), null);
  assert.equal(stepSpace(full, 0, 1, 0, true, 3, 2), null);
  // Shrinking still works, and never below one cell.
  assert.equal(stepSpace(full, 2, 0, -1, true, 3, 2)!.page.widgets[2].rowspan, 1);
  assert.equal(stepSpace(full, 0, -1, 0, true, 3, 2), null);

  // With a free cell the space moves and keeps its widget.
  const gap = page("1fr 1fr", "1fr", [at("cpu", 1, 1)]);
  const moved = stepSpace(gap, 0, 1, 0, false, 2, 1)!;
  assert.equal(moved.selected, 0);
  assert.deepEqual(moved.page.widgets[0], at("cpu", 2, 1));
});

// -- copy, cut and paste --------------------------------------------------------

test("a copy keeps widget, variant, options and size, not the place", () => {
  const source = { id: "clock", col: 2, row: 1, colspan: 2, rowspan: 1, variant: "compact", options: { tz: "UTC" } };
  const clip = clipOf(source);
  assert.deepEqual(clip, { id: "clock", variant: "compact", options: { tz: "UTC" }, colspan: 2, rowspan: 1 });
  // A deep copy: changing the original's options leaves the copy alone.
  (source.options as Record<string, unknown>).tz = "Europe/Berlin";
  assert.equal(clip.options?.tz, "UTC");
});

test("paste on a free cell uses the copied size where it fits", () => {
  const clip = { id: "clock", options: { a: 1 }, colspan: 2, rowspan: 2 };
  const target = page("1fr 1fr 1fr", "1fr 1fr", [{ id: "x", col: 3, row: 1, colspan: 1, rowspan: 1 }]);
  const result = pasteAt(target, clip, { col: 1, row: 1 }, 3, 2)!;
  assert.equal(result.index, 1);
  assert.deepEqual(result.page.widgets[1], { id: "clock", options: { a: 1 }, col: 1, row: 1, colspan: 2, rowspan: 2 });
  // At the edge it is cut to the grid; into another space it shrinks to one cell.
  assert.deepEqual(
    { ...pasteAt(page("1fr 1fr 1fr", "1fr 1fr", []), clip, { col: 3, row: 2 }, 3, 2)!.page.widgets[0], id: "" },
    { id: "", options: { a: 1 }, col: 3, row: 2, colspan: 1, rowspan: 1 },
  );
  const shrunk = pasteAt(target, clip, { col: 2, row: 1 }, 3, 2)!.page.widgets[1];
  assert.deepEqual([shrunk.colspan, shrunk.rowspan], [1, 1]);
  assert.equal(pasteAt(target, clip, { col: 3, row: 1 }, 3, 2), null);
});

test("paste without a place finds room, then a single cell, then gives up", () => {
  const clip = { id: "clock", colspan: 2, rowspan: 1 };
  const half = page("1fr 1fr", "1fr 1fr", [{ id: "x", col: 1, row: 1, colspan: 1, rowspan: 1 }]);
  const room = pasteFree(half, clip, 2, 2)!;
  assert.deepEqual(room.page.widgets[1], { id: "clock", col: 1, row: 2, colspan: 2, rowspan: 1 });
  const tight = page("1fr 1fr", "1fr", [{ id: "x", col: 1, row: 1, colspan: 1, rowspan: 1 }]);
  assert.deepEqual(pasteFree(tight, clip, 2, 1)!.page.widgets[1], { id: "clock", col: 2, row: 1, colspan: 1, rowspan: 1 });
  const full = page("1fr", "1fr", [{ id: "x", col: 1, row: 1, colspan: 1, rowspan: 1 }]);
  assert.equal(pasteFree(full, clip, 1, 1), null);
});

test("paste into a space replaces its widget and keeps the space", () => {
  const target = page("1fr 1fr", "1fr", [{ id: "x", col: 1, row: 1, colspan: 2, rowspan: 1, options: { old: true } }]);
  const next = pasteInto(target, 0, { id: "clock", variant: null, options: { tz: "UTC" }, colspan: 1, rowspan: 1 });
  assert.deepEqual(next.widgets[0], { id: "clock", variant: null, options: { tz: "UTC" }, col: 1, row: 1, colspan: 2, rowspan: 1 });
});

test("pages move in order", () => {
  assert.deepEqual(movePage(["a", "b", "c"], 2, 0), ["c", "a", "b"]);
  assert.deepEqual(movePage(["a", "b", "c"], 0, 1), ["b", "a", "c"]);
  const same = ["a", "b"];
  assert.equal(movePage(same, 0, 5), same);
});
