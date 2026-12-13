/**
 * The heartbeat strip's items, as the settings window edits them: a tile
 * option holding widget ids. The kiosk reads the same list in Heartbeat.qml
 * (`items`): strings, each once, at most three. The two must agree.
 */

import type { WidgetMeta } from "../types";

/** At most this many items in one strip. */
export const MAX_STRIP_ITEMS = 3;

/** The widgets that offer the strip an item (a manifest's `strip_item`). */
export function stripItemWidgets(meta: Record<string, WidgetMeta>): string[] {
  return Object.keys(meta)
    .filter((id) => meta[id]?.strip_item === true)
    .sort();
}

/** A tile's chosen items as the kiosk reads them. */
export function chosenItems(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const id of value) {
    if (out.length === MAX_STRIP_ITEMS) break;
    if (typeof id === "string" && id !== "" && !out.includes(id)) out.push(id);
  }
  return out;
}

/** What one row may show: its own item and those no other row has. */
export function choicesFor(row: number, chosen: string[], available: string[]): string[] {
  const others = chosen.filter((_, i) => i !== row);
  return available.filter((id) => !others.includes(id));
}

/** What can still be added: offered and not chosen, while there is room. */
export function addable(chosen: string[], available: string[]): string[] {
  if (chosen.length >= MAX_STRIP_ITEMS) return [];
  return available.filter((id) => !chosen.includes(id));
}
