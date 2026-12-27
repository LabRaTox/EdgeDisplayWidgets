/** The three rows of the start page, worked out from the catalog. */
import type { StoreEntry } from "../types";

/** The most tiles a row holds. */
export const ROW_LENGTH = 12;

export interface DiscoverRows {
  /** The newest plugin. It stands large on top, so `fresh` leaves it out. */
  hero: StoreEntry | null;
  fresh: StoreEntry[];
  updated: StoreEntry[];
  rated: StoreEntry[];
}

const time = (date: string) => Date.parse(date) || 0;

/** An older store does not name the date; then the latest version counts. */
export function firstRelease(plugin: StoreEntry): number {
  return time(plugin.first_released_at ?? plugin.latest.released_at);
}

export function discoverRows(catalog: StoreEntry[]): DiscoverRows {
  const latest = (p: StoreEntry) => time(p.latest.released_at);
  const score = (p: StoreEntry) => p.rating.up - p.rating.down;
  const top = (
    list: StoreEntry[],
    order: (a: StoreEntry, b: StoreEntry) => number,
    length = ROW_LENGTH,
  ) => [...list].sort((a, b) => order(a, b) || a.name.localeCompare(b.name)).slice(0, length);

  const byRelease = top(catalog, (a, b) => firstRelease(b) - firstRelease(a), ROW_LENGTH + 1);

  return {
    hero: byRelease[0] ?? null,
    fresh: byRelease.slice(1),
    updated: top(
      catalog.filter((p) => latest(p) > firstRelease(p)),
      (a, b) => latest(b) - latest(a),
    ),
    rated: top(
      catalog.filter((p) => score(p) > 0),
      (a, b) => score(b) - score(a) || b.rating.up - a.rating.up,
    ),
  };
}

export interface PopularEntry {
  slug: string;
  /** Downloads within the days the store names. */
  recent: number;
}

/** The most downloaded plugins, in the order of the store. */
export function popularRow(
  catalog: StoreEntry[],
  popular: PopularEntry[],
): { plugin: StoreEntry; recent: number }[] {
  const bySlug = new Map(catalog.map((p) => [p.slug, p]));
  return popular
    .flatMap(({ slug, recent }) => {
      const plugin = bySlug.get(slug);
      return plugin ? [{ plugin, recent }] : [];
    })
    .slice(0, ROW_LENGTH);
}
