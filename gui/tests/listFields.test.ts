/**
 * List settings in the settings form. Run with `npm test`.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { listText, withoutBlankEntries } from "../src/lib/listFields.ts";

test("entries show as lines of text, a mapping by its url or id", () => {
  assert.equal(listText("https://youtu.be/dQw4w9WgXcQ"), "https://youtu.be/dQw4w9WgXcQ");
  assert.equal(listText({ kind: "video", id: "dQw4w9WgXcQ" }), "dQw4w9WgXcQ");
  assert.equal(listText({ url: "https://www.youtube.com/playlist?list=PLx", id: "x" }),
    "https://www.youtube.com/playlist?list=PLx");
  assert.equal(listText(null), "");
  assert.equal(listText(42), "42");
});

test("blank lines go on save, everything else stays in order", () => {
  const settings = { enabled: true, entries: ["a", "", "  ", "b"], other: ["", "x"] };
  const out = withoutBlankEntries(settings, ["entries"]);
  assert.deepEqual(out.entries, ["a", "b"]);
  // Only the lists named are touched, and the input is left alone.
  assert.deepEqual(out.other, ["", "x"]);
  assert.deepEqual(settings.entries, ["a", "", "  ", "b"]);
});

test("nested lists, missing keys, and lists without blanks", () => {
  const settings = { govee: { devices: ["", "lamp"] }, mounts: ["/"] };
  const out = withoutBlankEntries(settings, ["govee.devices", "mounts", "absent", "govee.none"]);
  assert.deepEqual(out.govee.devices, ["lamp"]);
  assert.equal(out.mounts, settings.mounts);
  assert.equal(withoutBlankEntries(settings, []), settings);
});
