/**
 * The settings window's texts. Run with `npm test`.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

/** The keys as written. JSON.parse would keep only the last of two the same. */
function keys(language: string): string[] {
  const text = readFileSync(new URL(`../src/i18n/${language}.json`, import.meta.url), "utf8");
  return [...text.matchAll(/^\s*"([^"]+)"\s*:/gm)].map((m) => m[1]);
}

for (const language of ["en", "de"]) {
  test(`no text is defined twice (${language})`, () => {
    const all = keys(language);
    assert.ok(all.length > 0);
    assert.deepEqual(all.filter((k, i) => all.indexOf(k) !== i), []);
  });
}

test("both languages have the same texts", () => {
  assert.deepEqual(keys("en").sort(), keys("de").sort());
});
