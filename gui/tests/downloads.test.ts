import assert from "node:assert/strict";
import { test } from "node:test";

import { totalDownloads } from "../src/lib/downloads.ts";

test("all versions count together", () => {
  assert.equal(totalDownloads([{ downloads: 11 }, { downloads: 22 }]), 33);
  assert.equal(totalDownloads([{ downloads: 0 }]), 0);
});

test("without the versions there is no number", () => {
  assert.equal(totalDownloads(undefined), null);
  assert.equal(totalDownloads([]), null);
});
