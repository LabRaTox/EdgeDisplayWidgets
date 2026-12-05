/**
 * Lists in a module's settings (`type: "list"` fields), as the settings form
 * edits them: one line of text per entry.
 */

/**
 * One entry as a line of text. Entries are strings, but a config written by
 * hand may hold a mapping instead (the YouTube module takes
 * `{kind: video, id: ...}`); that shows as its url or id, which the module
 * reads back just the same once it is saved as text.
 */
export function listText(entry: unknown): string {
  if (typeof entry === "string") return entry;
  if (entry && typeof entry === "object") {
    const record = entry as Record<string, unknown>;
    return String(record.url ?? record.id ?? "");
  }
  return entry === null || entry === undefined ? "" : String(entry);
}

/**
 * The settings with blank lines taken out of the lists at `keys` (dotted
 * paths such as "govee.devices" work too).
 *
 * A row cleared while editing stays where it is until the save, so it does
 * not vanish under the cursor. Saved, it would reach the module as an entry:
 * a blank mount point, say, would hide every disk.
 */
export function withoutBlankEntries<T extends Record<string, unknown>>(settings: T, keys: string[]): T {
  let out: Record<string, unknown> = settings;
  for (const key of keys) out = dropBlanks(out, key.split("."));
  return out as T;
}

function dropBlanks(source: Record<string, unknown>, path: string[]): Record<string, unknown> {
  const [head, ...rest] = path;
  if (head === undefined || !(head in source)) return source;
  const value = source[head];
  if (rest.length > 0) {
    if (!value || typeof value !== "object" || Array.isArray(value)) return source;
    return { ...source, [head]: dropBlanks(value as Record<string, unknown>, rest) };
  }
  if (!Array.isArray(value)) return source;
  const kept = value.filter((entry) => typeof entry !== "string" || entry.trim() !== "");
  return kept.length === value.length ? source : { ...source, [head]: kept };
}
