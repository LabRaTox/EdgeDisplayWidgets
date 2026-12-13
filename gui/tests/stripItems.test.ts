/**
 * The heartbeat strip's items, as the settings window edits them. Run with
 * `npm test`. The kiosk reads the same list in Heartbeat.qml (`items`).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { addable, choicesFor, chosenItems, stripItemWidgets } from "../src/lib/stripItems.ts";
import type { WidgetMeta } from "../src/types.ts";

const meta = (stripItem: boolean) => ({ strip_item: stripItem }) as WidgetMeta;

test("only widgets that offer an item are offered", () => {
  const catalog = { weather: meta(true), clock: meta(false), cider: meta(true), cpu: {} as WidgetMeta };
  assert.deepEqual(stripItemWidgets(catalog), ["cider", "weather"]);
});

test("the list reads as the kiosk reads it", () => {
  assert.deepEqual(chosenItems(["weather", "weather", "", 3, "cider", "claude", "more"]),
                   ["weather", "cider", "claude"]);
  assert.deepEqual(chosenItems(undefined), []);
  assert.deepEqual(chosenItems("weather"), []);
});

test("a row offers its own item and none another row has", () => {
  const available = ["cider", "claude", "weather"];
  assert.deepEqual(choicesFor(0, ["weather", "cider"], available), ["claude", "weather"]);
  assert.deepEqual(choicesFor(1, ["weather", "cider"], available), ["cider", "claude"]);
});

test("nothing more is added past three", () => {
  const available = ["a", "b", "c", "d"];
  assert.deepEqual(addable(["a"], available), ["b", "c", "d"]);
  assert.deepEqual(addable(["a", "b", "c"], available), []);
});
