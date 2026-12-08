/**
 * A pinned strip, as the settings window sees it. Run with `npm test`.
 * The kiosk's side is tests/test_kiosk_grid.py; the two must agree.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { clipOf, findPin, pageFrame, PANEL, pinEdge, pinThickness } from "../src/lib/gridTracks.ts";
import type { Page, WidgetPlacement } from "../src/types.ts";

const at = (id: string, col: number, row: number, colspan = 1, rowspan = 1, pinned?: boolean): WidgetPlacement =>
  ({ id, col, row, colspan, rowspan, ...(pinned ? { pinned } : {}) });
const page = (columns: string, rows: string, widgets: WidgetPlacement[]): Page =>
  ({ id: "p", title: "p", grid: { columns, rows, areas: [] }, widgets });

test("a pin needs a space along a whole edge", () => {
  const cases: [WidgetPlacement, string | null][] = [
    [at("a", 1, 1, 1, 4), "left"],
    [at("a", 1, 1, 2, 4), "left"],
    [at("a", 5, 1, 1, 4), "right"],
    [at("a", 1, 1, 5, 1), "top"],
    [at("a", 1, 4, 5, 1), "bottom"],
    [at("a", 1, 1, 1, 3), null],
    [at("a", 2, 1, 1, 4), null],
    [at("a", 1, 2, 5, 1), null],
    [at("a", 1, 1, 5, 4), null],
  ];
  for (const [w, edge] of cases) assert.equal(pinEdge(w, 5, 4), edge, JSON.stringify(w));
});

test("the first pinned space on an edge is the strip, an empty one is not", () => {
  const pages = [
    page("1fr 1fr 1fr", "1fr", [at("inside", 2, 1, 1, 1, true)]),
    page("1fr 1fr", "1fr", [at("", 1, 1, 1, 1, true), at("hb", 2, 1, 1, 1, true)]),
  ];
  const pin = findPin(pages);
  assert.equal(pin?.page, 1);
  assert.equal(pin?.index, 1);
  assert.equal(pin?.edge, "right");
  assert.equal(findPin([page("1fr", "1fr", [at("a", 1, 1)])]), null);
});

test("a thin left strip: its thickness, and the frame other pages get", () => {
  const home = page("0.22fr 2.13fr 1.75fr 3.34fr 0.36fr", "1fr 1fr 1fr 1fr", [
    at("heartbeat", 1, 1, 1, 4, true),
  ]);
  const pin = findPin([home])!;
  const thick = pinThickness([home], pin, 12);
  // The kiosk's grid.py measures 70.2 for the same page.
  assert.ok(Math.abs(thick - 70.2) < 0.05, String(thick));
  const frame = pageFrame(12, { edge: "left", thickness: thick });
  assert.ok(Math.abs(frame.x - (12 + thick + 12)) < 1e-9);
  assert.equal(frame.x + frame.width, PANEL.width - 12);
  assert.deepEqual(pageFrame(12, null), { x: 12, y: 12, width: PANEL.width - 24, height: PANEL.height - 24 });
  const top = pageFrame(12, { edge: "bottom", thickness: 40 });
  assert.equal(top.height, PANEL.height - 24 - 52);
});

test("a copy of the pinned strip starts unpinned", () => {
  const clip = clipOf(at("heartbeat", 1, 1, 1, 4, true));
  assert.equal("pinned" in clip, false);
  assert.equal(clip.id, "heartbeat");
  assert.equal(clip.rowspan, 4);
});
