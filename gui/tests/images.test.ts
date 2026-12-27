import assert from "node:assert/strict";
import { test } from "node:test";

import { screenshotCount, storeScreenshotCount } from "../src/lib/images.ts";

test("a language with pictures of its own uses them", () => {
  assert.equal(screenshotCount("en", 3, { en: 1 }), 1);
  assert.equal(storeScreenshotCount("en", { screenshot_urls: ["a", "b"], screenshot_urls_i18n: { en: ["c"] } }), 1);
});

test("any other language gets the general ones", () => {
  assert.equal(screenshotCount("de", 3, { en: 1 }), 3);
  assert.equal(screenshotCount("en", 3, { en: 0 }), 3);
  assert.equal(storeScreenshotCount("en", { screenshot_urls: ["a"], screenshot_urls_i18n: { en: [] } }), 1);
});

test("plugins, stores and backends without the field work as before", () => {
  assert.equal(screenshotCount("en", 2, undefined), 2);
  assert.equal(screenshotCount("en", undefined, undefined), 0);
  assert.equal(storeScreenshotCount("en", { screenshot_urls: ["a", "b"] }), 2);
  assert.equal(storeScreenshotCount("en", {}), 0);
});
