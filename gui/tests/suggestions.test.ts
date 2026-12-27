/** What a list row suggests while it is edited. Run with `npm test`. */

import assert from "node:assert/strict";
import { test } from "node:test";

import { suggest, suggestionsOf } from "../src/lib/suggestions.ts";

const apps = suggestionsOf({ options: ["", "Discord", "KDE Connect", "Konsole", "org.x"], option_labels: ["", "", "", "", "Paint"] });
const names = (text: string, others: string[] = []) => suggest(apps, text, others).map((a) => a.label);

test("the empty choice of a select is no suggestion", () => {
  assert.equal(apps.length, 4);
  assert.deepEqual(suggestionsOf({ options: null }), []);
});

test("typing narrows down, the beginning of a name first", () => {
  assert.deepEqual(names("con"), ["KDE Connect"]);
  assert.deepEqual(names("ko"), ["Konsole"]);
  assert.deepEqual(names("d"), ["Discord", "KDE Connect"]);
  assert.deepEqual(names("pai"), ["Paint"]);
  assert.deepEqual(names("nothing"), []);
});

test("an empty or complete row offers all but what other rows have", () => {
  assert.deepEqual(names("", ["discord "]), ["KDE Connect", "Konsole", "Paint"]);
  assert.deepEqual(names("Konsole", ["Discord"]), ["KDE Connect", "Konsole", "Paint"]);
});
