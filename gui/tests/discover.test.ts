/**
 * The rows of the store's start page. Run with `npm test`.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { discoverRows, popularRow, ROW_LENGTH } from "../src/lib/discover.ts";
import type { StoreEntry } from "../src/types.ts";

function entry(slug: string, first: string | undefined, latest: string, up = 0, down = 0) {
  return {
    slug,
    name: slug,
    rating: { up, down },
    first_released_at: first,
    latest: { released_at: latest },
  } as unknown as StoreEntry;
}

const slugs = (list: StoreEntry[]) => list.map((e) => e.slug);

test("new goes by the first release, updated by the latest", () => {
  const rows = discoverRows([
    entry("old", "2026-01-01", "2026-06-01"),
    entry("new", "2026-05-01", "2026-05-01"),
    entry("older", "2025-01-01", "2026-05-20"),
  ]);
  assert.equal(rows.hero?.slug, "new");
  assert.deepEqual(slugs(rows.fresh), ["old", "older"]);
  assert.deepEqual(slugs(rows.updated), ["old", "older"]);
});

test("a store without first dates claims no updates", () => {
  const rows = discoverRows([entry("a", undefined, "2026-01-01"), entry("b", undefined, "2026-02-01")]);
  assert.equal(rows.hero?.slug, "b");
  assert.deepEqual(slugs(rows.fresh), ["a"]);
  assert.deepEqual(rows.updated, []);
});

test("rated holds only what more people like than dislike", () => {
  const day = "2026-01-01";
  const rows = discoverRows([
    entry("none", day, day),
    entry("split", day, day, 2, 2),
    entry("good", day, day, 3, 1),
    entry("best", day, day, 5, 0),
    entry("more", day, day, 4, 2),
  ]);
  assert.deepEqual(slugs(rows.rated), ["best", "more", "good"]);
});

test("a row ends at its length", () => {
  const many = Array.from({ length: ROW_LENGTH + 5 }, (_, i) => entry(`p${i}`, "2026-01-01", "2026-01-01"));
  assert.equal(discoverRows(many).fresh.length, ROW_LENGTH);
});

test("popular keeps the order of the store and skips what the catalog lacks", () => {
  const day = "2026-01-01";
  const row = popularRow(
    [entry("a", day, day), entry("b", day, day)],
    [
      { slug: "b", recent: 9 },
      { slug: "gone", recent: 5 },
      { slug: "a", recent: 2 },
    ],
  );
  assert.deepEqual(row.map(({ plugin, recent }) => [plugin.slug, recent]), [["b", 9], ["a", 2]]);
});

test("an empty store has nothing on top", () => {
  assert.equal(discoverRows([]).hero, null);
});
