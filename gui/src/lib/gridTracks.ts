/**
 * The page grid as the layout designer edits it.
 *
 * The config keeps a page's tracks as a CSS template (`0.2fr 3fr 2fr`), and
 * the kiosk turns that into pixels with its own arithmetic
 * (`shell/qml_kiosk/grid.py`). The designer draws with the same arithmetic,
 * so a space shown here has the size it gets on the panel. A template is only
 * written back when a track was actually changed, so one typed by hand stays
 * as it was until then.
 *
 * Pure functions, no React: the tests run them directly under Node.
 */

import type { Page, WidgetPlacement } from "../types";

export type Track =
  /** A share of the free space such as `2fr`, written as `minmax(<min>, 2fr)` when `min` is set. */
  | { kind: "fr"; value: number; min?: string }
  | { kind: "px"; value: number }
  /** Anything else, kept verbatim. The kiosk gives it one equal share. */
  | { kind: "raw"; text: string };

export type Axis = "columns" | "rows";

/** A placement's position, 1-based as in the config. */
export interface Rect {
  col: number;
  row: number;
  colspan: number;
  rowspan: number;
}

/** The Xeneon Edge, in pixels. */
export const PANEL = { width: 2560, height: 720 } as const;

/** No track is dragged smaller than this, in panel pixels. */
export const MIN_TRACK = 24;

/** A dragged line within this many panel pixels of the middle snaps to it. */
const SNAP_EQUAL = 12;

const NUM = String.raw`(\d*\.?\d+)`;
const PX = new RegExp(`^${NUM}px$`);
const FR = new RegExp(`^${NUM}fr$`);
const MINMAX = new RegExp(String.raw`^minmax\(\s*([^,]+?)\s*,\s*${NUM}fr\s*\)$`);
/** One track: a whole `minmax(...)`, spaces inside included, or a run of non-space. */
const TOKEN = /minmax\([^)]*\)|\S+/g;
const REPEAT = /repeat\(\s*(\d+)\s*,\s*((?:[^()]|\([^()]*\))*)\)/g;

export function parseTracks(template: string): Track[] {
  const expanded = template.replace(REPEAT, (_, count: string, body: string) =>
    Array<string>(Number(count)).fill(body.trim()).join(" "),
  );
  const out: Track[] = [];
  for (const token of expanded.match(TOKEN) ?? []) {
    let match: RegExpExecArray | null;
    if ((match = PX.exec(token))) out.push({ kind: "px", value: Number(match[1]) });
    else if ((match = FR.exec(token))) out.push({ kind: "fr", value: Number(match[1]) });
    else if ((match = MINMAX.exec(token)))
      out.push({ kind: "fr", value: Number(match[2]), min: match[1] });
    else out.push({ kind: "raw", text: token });
  }
  return out.length > 0 ? out : [{ kind: "fr", value: 1 }];
}

/** Two decimals at most, always with a leading digit: the kiosk once read `.5fr` as `1fr`. */
function num(value: number): string {
  return String(Math.round(value * 100) / 100);
}

export function formatTrack(track: Track): string {
  switch (track.kind) {
    case "fr":
      return track.min !== undefined
        ? `minmax(${track.min}, ${num(track.value)}fr)`
        : `${num(track.value)}fr`;
    case "px":
      return `${num(track.value)}px`;
    case "raw":
      return track.text;
  }
}

export function formatTracks(tracks: Track[]): string {
  return tracks.map(formatTrack).join(" ");
}

const fixedOf = (t: Track) => (t.kind === "px" ? t.value : 0);
const stretchOf = (t: Track) => (t.kind === "fr" ? t.value : t.kind === "raw" ? 1 : 0);
const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

/**
 * Start and size of every track along one axis, in panel pixels.
 *
 * `grid.spans` in the kiosk, line for line: fixed tracks first, then the
 * gaps, and the rest shared by the stretch factors.
 */
export function trackSpans(tracks: Track[], total: number, gap: number): [number, number][] {
  const fixed = sum(tracks.map(fixedOf));
  const stretch = sum(tracks.map(stretchOf));
  const free = Math.max(0, total - gap * (tracks.length - 1) - fixed);
  let start = 0;
  return tracks.map((track) => {
    const size = fixedOf(track) + (stretch > 0 ? (free * stretchOf(track)) / stretch : 0);
    const span: [number, number] = [start, size];
    start += size + gap;
    return span;
  });
}

/** The page's inner size along one axis: the panel less the page margin. */
export function innerSize(axis: Axis, gap: number): number {
  return (axis === "columns" ? PANEL.width : PANEL.height) - 2 * gap;
}

/**
 * Move the line between track `line - 1` and track `line` (0-based tracks, so
 * `line` runs from 1 to `tracks.length - 1`) by `delta` panel pixels.
 *
 * Only the two tracks beside the line change size; every other track keeps
 * its pixels and its value. A `px` track stays in pixels, anything else
 * becomes an `fr` share. The outer edges of the page are not lines that move.
 */
export function moveLine(
  tracks: Track[],
  line: number,
  delta: number,
  total: number,
  gap: number,
): Track[] {
  if (line <= 0 || line >= tracks.length) return tracks;
  const sizes = trackSpans(tracks, total, gap).map(([, size]) => size);
  const a = line - 1;
  const b = line;
  const pair = sizes[a] + sizes[b];
  const low = Math.min(MIN_TRACK, sizes[a]);
  const high = Math.max(low, pair - Math.min(MIN_TRACK, sizes[b]));
  let nextA = Math.min(high, Math.max(low, sizes[a] + delta));
  if (Math.abs(nextA - pair / 2) < SNAP_EQUAL) nextA = pair / 2;
  const target = [...sizes];
  target[a] = nextA;
  target[b] = pair - nextA;

  // Stretch per pixel as it is now. Converting the two new sizes with it is
  // what leaves the other stretch tracks exactly where they were, also when
  // one of the pair is in pixels and the free space changes.
  const stretch = sum(tracks.map(stretchOf));
  const free = Math.max(0, total - gap * (tracks.length - 1) - sum(tracks.map(fixedOf)));
  const perPixel = free > 0 && stretch > 0 ? stretch / free : 0.01;

  return tracks.map((track, index): Track => {
    if (index !== a && index !== b) return track;
    if (track.kind === "px") return { kind: "px", value: target[index] };
    if (track.kind === "fr") return { ...track, value: target[index] * perPixel };
    return { kind: "fr", value: target[index] * perPixel };
  });
}

/**
 * A new track at `at` (0-based), sized like the average of the `fr` tracks so
 * it does not come out as a sliver next to `3fr` neighbours.
 */
export function insertTrack(tracks: Track[], at: number): Track[] {
  const shares = tracks.flatMap((t) => (t.kind === "fr" ? [t.value] : []));
  const value = shares.length > 0 ? Math.round((sum(shares) / shares.length) * 100) / 100 : 1;
  const like = tracks[at - 1] ?? tracks[at];
  const added: Track =
    like?.kind === "fr" && like.min !== undefined
      ? { kind: "fr", value, min: like.min }
      : { kind: "fr", value };
  return [...tracks.slice(0, at), added, ...tracks.slice(at)];
}

const startOf = (w: Rect, axis: Axis) => (axis === "columns" ? w.col : w.row);
const spanOf = (w: Rect, axis: Axis) => (axis === "columns" ? w.colspan : w.rowspan);
const place = <T extends Rect>(w: T, axis: Axis, start: number, span: number): T =>
  axis === "columns" ? { ...w, col: start, colspan: span } : { ...w, row: start, rowspan: span };

/**
 * Insert a track at `at` (0-based) and keep every space on the cells it had:
 * spaces after it move along, spaces across it grow by one.
 */
export function insertTrackInPage(page: Page, axis: Axis, at: number): Page {
  const tracks = insertTrack(parseTracks(page.grid[axis]), at);
  const position = at + 1;
  return {
    ...page,
    grid: { ...page.grid, [axis]: formatTracks(tracks) },
    widgets: page.widgets.map((w) => {
      const start = startOf(w, axis);
      const span = spanOf(w, axis);
      if (start >= position) return place(w, axis, start + 1, span);
      if (start + span - 1 >= position) return place(w, axis, start, span + 1);
      return w;
    }),
  };
}

export type RemoveResult =
  | { ok: true; page: Page }
  | { ok: false; reason: "last" }
  | { ok: false; reason: "occupied"; widget: WidgetPlacement };

/**
 * Remove track `index` (0-based). Spaces across it shrink by one, empty
 * spaces that only sat in it go with it. A widget that only sits in it would
 * be lost, so that is refused and the widget named instead.
 */
export function removeTrackFromPage(page: Page, axis: Axis, index: number): RemoveResult {
  const tracks = parseTracks(page.grid[axis]);
  if (tracks.length <= 1) return { ok: false, reason: "last" };
  const position = index + 1;
  const widgets: WidgetPlacement[] = [];
  for (const w of page.widgets) {
    const start = startOf(w, axis);
    const span = spanOf(w, axis);
    if (start + span - 1 < position) widgets.push(w);
    else if (start > position) widgets.push(place(w, axis, start - 1, span));
    else if (span > 1) widgets.push(place(w, axis, start, span - 1));
    else if (w.id !== "") return { ok: false, reason: "occupied", widget: w };
  }
  return {
    ok: true,
    page: {
      ...page,
      grid: { ...page.grid, [axis]: formatTracks(tracks.filter((_, i) => i !== index)) },
      widgets,
    },
  };
}

export function overlaps(a: Rect, b: Rect): boolean {
  return (
    a.col < b.col + b.colspan &&
    b.col < a.col + a.colspan &&
    a.row < b.row + b.rowspan &&
    b.row < a.row + a.rowspan
  );
}

/** Whether `rect` runs into any placement but the one at `except`. */
export function collides(rect: Rect, widgets: Rect[], except: number | null = null): boolean {
  return widgets.some((w, i) => i !== except && overlaps(rect, w));
}

export function insideGrid(rect: Rect, columns: number, rows: number): boolean {
  return (
    rect.col >= 1 &&
    rect.row >= 1 &&
    rect.col + rect.colspan - 1 <= columns &&
    rect.row + rect.rowspan - 1 <= rows
  );
}

/** The first cell no space covers, row by row, or null on a full page. */
export function firstFreeCell(widgets: Rect[], columns: number, rows: number): Rect | null {
  for (let row = 1; row <= rows; row += 1)
    for (let col = 1; col <= columns; col += 1) {
      const cell = { col, row, colspan: 1, rowspan: 1 };
      if (!collides(cell, widgets)) return cell;
    }
  return null;
}

/** The track (0-based) a position along the axis falls into; gaps split down the middle. */
export function trackAt(spans: [number, number][], position: number): number {
  for (let i = 0; i < spans.length - 1; i += 1) {
    const end = spans[i][0] + spans[i][1];
    if (position < (end + spans[i + 1][0]) / 2) return i;
  }
  return Math.max(0, spans.length - 1);
}

/** The placement covering a cell, or null. `except` is left out of the search. */
export function spaceAt(
  widgets: Rect[],
  cell: { col: number; row: number },
  except: number | null = null,
): number | null {
  const index = widgets.findIndex(
    (w, i) =>
      i !== except &&
      cell.col >= w.col &&
      cell.col < w.col + w.colspan &&
      cell.row >= w.row &&
      cell.row < w.row + w.rowspan,
  );
  return index < 0 ? null : index;
}

/** Everything a placement says about its widget, without where it sits. */
function contentOf(w: WidgetPlacement): Omit<WidgetPlacement, keyof Rect | "area"> {
  const { col: _col, row: _row, colspan: _colspan, rowspan: _rowspan, area: _area, ...content } = w;
  return content;
}

/**
 * A copied widget: what it is, how it is set up and how large its space was.
 * It outlives a page switch, so it can be pasted onto another page.
 */
export type Clip = Omit<WidgetPlacement, "col" | "row" | "area">;

export function clipOf(w: WidgetPlacement): Clip {
  // A copy starts unpinned: one strip is pinned at a time, and that stays the
  // original (see findPin).
  const { pinned: _pinned, ...content } = contentOf(w);
  // A deep copy: the options of the copy must not change with the original.
  return JSON.parse(JSON.stringify({ ...content, colspan: w.colspan, rowspan: w.rowspan }));
}

function placed(clip: Clip, rect: Rect): WidgetPlacement {
  const { colspan: _colspan, rowspan: _rowspan, ...content } = JSON.parse(JSON.stringify(clip)) as Clip;
  return { ...content, ...rect };
}

/**
 * Paste onto a free cell: a space of the copied size starting there, smaller
 * where the grid ends, or one cell when that runs into another space. Null
 * when the cell itself is taken.
 */
export function pasteAt(
  page: Page,
  clip: Clip,
  cell: { col: number; row: number },
  columns: number,
  rows: number,
): { page: Page; index: number } | null {
  const one = { ...cell, colspan: 1, rowspan: 1 };
  if (!insideGrid(one, columns, rows) || collides(one, page.widgets)) return null;
  const full = {
    ...cell,
    colspan: Math.max(1, Math.min(clip.colspan, columns - cell.col + 1)),
    rowspan: Math.max(1, Math.min(clip.rowspan, rows - cell.row + 1)),
  };
  const rect = collides(full, page.widgets) ? one : full;
  return { page: { ...page, widgets: [...page.widgets, placed(clip, rect)] }, index: page.widgets.length };
}

/**
 * Paste without a place given: the first spot where the copied size fits,
 * else the first free cell. Null on a full page.
 */
export function pasteFree(
  page: Page,
  clip: Clip,
  columns: number,
  rows: number,
): { page: Page; index: number } | null {
  for (let row = 1; row <= rows; row += 1)
    for (let col = 1; col <= columns; col += 1) {
      const rect = { col, row, colspan: clip.colspan, rowspan: clip.rowspan };
      if (insideGrid(rect, columns, rows) && !collides(rect, page.widgets))
        return { page: { ...page, widgets: [...page.widgets, placed(clip, rect)] }, index: page.widgets.length };
    }
  const cell = firstFreeCell(page.widgets, columns, rows);
  return cell ? pasteAt(page, { ...clip, colspan: 1, rowspan: 1 }, cell, columns, rows) : null;
}

/** Paste into an existing space: its widget is replaced, the space stays. */
export function pasteInto(page: Page, index: number, clip: Clip): Page {
  return {
    ...page,
    widgets: page.widgets.map((w, i) =>
      i === index
        ? placed(clip, { col: w.col, row: w.row, colspan: w.colspan, rowspan: w.rowspan })
        : w,
    ),
  };
}

/** The pages with one moved to another position. */
export function movePage<T>(pages: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= pages.length || to >= pages.length) return pages;
  const next = pages.slice();
  const [page] = next.splice(from, 1);
  next.splice(to, 0, page);
  return next;
}

/**
 * Trade the widgets of two spaces, with their variant and options. The spaces
 * stay where they are: this is a widget dropped onto another space.
 */
export function swapContents(page: Page, a: number, b: number): Page {
  const first = page.widgets[a];
  const second = page.widgets[b];
  if (!first || !second || a === b) return page;
  const place = (w: WidgetPlacement): Rect => ({
    col: w.col,
    row: w.row,
    colspan: w.colspan,
    rowspan: w.rowspan,
  });
  return {
    ...page,
    widgets: page.widgets.map((w, i) =>
      i === a ? { ...contentOf(second), ...place(first) } : i === b ? { ...contentOf(first), ...place(second) } : w,
    ),
  };
}

/**
 * One arrow key on the selected space: the page after it and the space that
 * is selected then, or null when the step is not possible.
 *
 * A move goes into free cells. When the space next to it is in the way, the
 * two trade their widgets instead, as dragging one onto the other does, and
 * the selection follows the widget. A full page has no free cells, and the
 * arrows would otherwise do nothing on it. A resize (`resize`) only grows into
 * free cells and never below one cell.
 */
export function stepSpace(
  page: Page,
  index: number,
  dx: number,
  dy: number,
  resize: boolean,
  columns: number,
  rows: number,
): { page: Page; selected: number } | null {
  const w = page.widgets[index];
  if (!w) return null;
  const rect = resize
    ? { col: w.col, row: w.row, colspan: w.colspan + dx, rowspan: w.rowspan + dy }
    : { col: w.col + dx, row: w.row + dy, colspan: w.colspan, rowspan: w.rowspan };
  if (rect.colspan < 1 || rect.rowspan < 1 || !insideGrid(rect, columns, rows)) return null;
  if (!collides(rect, page.widgets, index)) {
    return {
      page: { ...page, widgets: page.widgets.map((p, i) => (i === index ? { ...p, ...rect } : p)) },
      selected: index,
    };
  }
  if (resize) return null;
  // The cell just past the edge the step goes over.
  const probe = {
    col: dx > 0 ? w.col + w.colspan : dx < 0 ? w.col - 1 : w.col,
    row: dy > 0 ? w.row + w.rowspan : dy < 0 ? w.row - 1 : w.row,
  };
  const neighbour = spaceAt(page.widgets, probe, index);
  if (neighbour === null) return null;
  return { page: swapContents(page, index, neighbour), selected: neighbour };
}

export type WidgetSlot = { index: number } | { cell: Rect };

/**
 * Where a widget added without a target goes: the selected space if it is
 * empty, else the first empty space, else a new one-cell space on the first
 * free cell. Null when the page has neither.
 */
export function slotForNewWidget(
  widgets: WidgetPlacement[],
  selected: number | null,
  columns: number,
  rows: number,
): WidgetSlot | null {
  if (selected !== null && widgets[selected]?.id === "") return { index: selected };
  const empty = widgets.findIndex((w) => w.id === "");
  if (empty >= 0) return { index: empty };
  const cell = firstFreeCell(widgets, columns, rows);
  return cell ? { cell } : null;
}

// ---------------------------------------------------------- a pinned strip
//
// A pinned tile stays where it is while the pages swipe past. It pins from a
// space that runs along a whole edge of its page; that page keeps its look,
// and every other page is laid out in what the strip leaves. The kiosk does the
// same in grid.py (`pin_edge`, `split_pin`, `pin_thickness`), and these
// have to agree with it.

export type Edge = "left" | "right" | "top" | "bottom";

/** The edge a space runs along in full, or null. A whole-page space has none. */
export function pinEdge(w: Rect, columns: number, rows: number): Edge | null {
  const lastCol = w.col + w.colspan - 1;
  const lastRow = w.row + w.rowspan - 1;
  const fullHeight = w.row === 1 && lastRow >= rows;
  const fullWidth = w.col === 1 && lastCol >= columns;
  if (fullHeight && fullWidth) return null;
  if (fullHeight) {
    if (w.col === 1) return "left";
    if (lastCol >= columns) return "right";
  }
  if (fullWidth) {
    if (w.row === 1) return "top";
    if (lastRow >= rows) return "bottom";
  }
  return null;
}

/** The edge of a space on its page, from the page's own grid. */
export function pinEdgeOn(page: Page, w: Rect): Edge | null {
  return pinEdge(w, parseTracks(page.grid.columns).length, parseTracks(page.grid.rows).length);
}

export interface Pin {
  /** The page it was designed on, and its index there. */
  page: number;
  index: number;
  edge: Edge;
  placement: WidgetPlacement;
}

/**
 * The strip the display pins: the first space marked `pinned` that holds a
 * widget and runs along a whole edge. Any other marked one is an ordinary
 * tile there.
 */
export function findPin(pages: Page[]): Pin | null {
  for (let p = 0; p < pages.length; p++) {
    const page = pages[p]!;
    for (let i = 0; i < page.widgets.length; i++) {
      const w = page.widgets[i]!;
      if (!w.pinned || !w.id) continue;
      const edge = pinEdgeOn(page, w);
      if (edge) return { page: p, index: i, edge, placement: w };
    }
  }
  return null;
}

/** How wide (left, right) or tall (top, bottom) the pinned strip is, in panel pixels. */
export function pinThickness(pages: Page[], pin: Pin, gap: number): number {
  const across = pin.edge === "left" || pin.edge === "right";
  const axis: Axis = across ? "columns" : "rows";
  const page = pages[pin.page]!;
  const laid = trackSpans(parseTracks(page.grid[axis]), innerSize(axis, gap), gap);
  const w = pin.placement;
  const first = (across ? w.col : w.row) - 1;
  const last = Math.min(first + (across ? w.colspan : w.rowspan), laid.length) - 1;
  if (!laid[first] || !laid[last]) return 0;
  return laid[last][0] + laid[last][1] - laid[first][0];
}

/** Where a page's grid sits on the panel, in panel pixels. */
export interface Frame {
  x: number;
  y: number;
  width: number;
  height: number;
}

/**
 * The whole page inside its margin, or, for a page the pinned strip is not on,
 * what the strip leaves: it and a gap come off its edge.
 */
export function pageFrame(gap: number, reserved: { edge: Edge; thickness: number } | null): Frame {
  const frame = {
    x: gap,
    y: gap,
    width: innerSize("columns", gap),
    height: innerSize("rows", gap),
  };
  if (!reserved) return frame;
  const room = reserved.thickness + gap;
  switch (reserved.edge) {
    case "left":
      return { ...frame, x: frame.x + room, width: frame.width - room };
    case "right":
      return { ...frame, width: frame.width - room };
    case "top":
      return { ...frame, y: frame.y + room, height: frame.height - room };
    case "bottom":
      return { ...frame, height: frame.height - room };
  }
}
