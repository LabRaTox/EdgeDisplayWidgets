import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  type Axis,
  type Clip,
  type Edge,
  type Rect,
  type Track,
  type WidgetSlot,
  PANEL,
  clipOf,
  collides,
  firstFreeCell,
  formatTracks,
  insertTrackInPage,
  insideGrid,
  moveLine,
  pageFrame,
  parseTracks,
  pasteAt,
  pasteFree,
  pasteInto,
  removeTrackFromPage,
  slotForNewWidget,
  spaceAt,
  stepSpace,
  swapContents,
  trackAt,
  trackSpans,
} from "../lib/gridTracks";
import type { Page } from "../types";
import { ContextMenu, type MenuItem } from "./ContextMenu";
import { Icon } from "./Icon";

/**
 * The page drawn to scale, edited by hand.
 *
 * Positions come from the kiosk's own track arithmetic (see gridTracks.ts),
 * not from a CSS grid, so a space here has the size and place it gets on the
 * panel, page margin and theme gap included.
 *
 * What can be dragged:
 *   - a space's inner edge, or a line on a ruler: the line between two
 *     columns or rows, which resizes both of them for every space on it
 *   - a space's bottom-right corner: how many cells it covers
 *   - a space's middle: onto empty cells it moves the space; onto another
 *     space it trades widgets with it, the spaces staying where they are
 *   - across empty cells: a new, empty space
 *
 * A right click opens a menu for the space or cell under it, and a double
 * click (or Enter) configures the widget in a space, or picks one for an
 * empty space. Ctrl+C, Ctrl+X and Ctrl+V copy, cut and paste a widget with
 * its settings; the copy stays when another page is opened.
 *
 * A drag is shown as a preview and handed up as one change when it ends, so
 * one drag is one undo step.
 */

interface Props {
  page: Page;
  /** The theme's `--gap`: the page margin and the space between tiles. */
  gap: number;
  /**
   * A strip pinned on another page: it keeps this band along an edge, and this
   * page is designed in what is left, as the display will show it.
   */
  reserved: { edge: Edge; thickness: number; label: string } | null;
  /** The space on this page that is the pinned strip, if it is here. */
  pinIndex: number | null;
  selected: number | null;
  onSelect: (index: number | null) => void;
  onChange: (page: Page) => void;
  nameOf: (id: string) => string;
  /** Open the Configure dialog for the widget in a space. */
  onConfigure: (index: number) => void;
  /** Pick a widget for a space, or for a new one-cell space on a cell. */
  onRequestWidget: (slot: WidgetSlot) => void;
  /** The copied widget, kept by the page list so it reaches other pages. */
  clipboard: Clip | null;
  onCopy: (clip: Clip) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
}

type Cell = { col: number; row: number };

type Drag =
  | { kind: "line"; axis: Axis; line: number }
  | { kind: "move"; index: number; from: Cell; origin: Rect }
  | { kind: "span"; index: number; origin: Rect }
  | { kind: "draw"; from: Cell };

type Band = { rect: Rect; valid: boolean };

/** Pointer travel, in screen pixels, before a press counts as a drag. */
const DRAG_THRESHOLD = 3;

const clamp = (value: number, low: number, high: number) =>
  Math.min(Math.max(value, low), Math.max(low, high));

/** Start and length of `count` tracks from `first` (1-based), pulled onto the grid like the kiosk does. */
function extent(spans: [number, number][], first: number, count: number): [number, number] {
  if (spans.length === 0) return [0, 0];
  const a = clamp(first - 1, 0, spans.length - 1);
  const b = clamp(a + Math.max(1, count) - 1, a, spans.length - 1);
  return [spans[a][0], spans[b][0] + spans[b][1] - spans[a][0]];
}

function shortLabel(track: Track): string {
  if (track.kind === "raw") return track.text;
  const value = String(Math.round(track.value * 100) / 100);
  return track.kind === "px" ? `${value}px` : `${value}fr`;
}

function withRect(page: Page, index: number, rect: Rect): Page {
  return {
    ...page,
    widgets: page.widgets.map((w, i) => (i === index ? { ...w, ...rect } : w)),
  };
}

/** The panel pixels a strip pinned on another page keeps, on the canvas. */
function pinStrip(reserved: { edge: Edge; thickness: number }, gap: number, scale: number) {
  const across = reserved.edge === "left" || reserved.edge === "right";
  const inner = { width: PANEL.width - 2 * gap, height: PANEL.height - 2 * gap };
  const size = reserved.thickness;
  return {
    left: (reserved.edge === "right" ? PANEL.width - gap - size : gap) * scale,
    top: (reserved.edge === "bottom" ? PANEL.height - gap - size : gap) * scale,
    width: (across ? size : inner.width) * scale,
    height: (across ? inner.height : size) * scale,
  };
}

export function LayoutDesigner({
  page,
  gap,
  reserved,
  pinIndex,
  selected,
  onSelect,
  onChange,
  nameOf,
  onConfigure,
  onRequestWidget,
  clipboard,
  onCopy,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
}: Props) {
  const { t } = useTranslation();
  const canvasRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [preview, setPreview] = useState<Page | null>(null);
  const previewRef = useRef<Page | null>(null);
  const [band, setBand] = useState<Band | null>(null);
  const bandRef = useRef<Band | null>(null);
  const [active, setActive] = useState<Drag | null>(null);
  const [track, setTrack] = useState<{ axis: Axis; index: number } | null>(null);
  // While a space is carried over another one: that one, and where the
  // pointer is (canvas pixels) for the label that follows it.
  const [drop, setDrop] = useState<number | null>(null);
  const dropRef = useRef<number | null>(null);
  const [ghost, setGhost] = useState<{ x: number; y: number } | null>(null);
  const [menu, setMenu] = useState<{ x: number; y: number; items: MenuItem[] } | null>(null);
  const closeMenu = useCallback(() => setMenu(null), []);
  // The space an arrow key could not move, shaken once.
  const [blocked, setBlocked] = useState<number | null>(null);

  useLayoutEffect(() => {
    const element = canvasRef.current;
    if (!element) return;
    setWidth(element.clientWidth);
    const observer = new ResizeObserver(() => setWidth(element.clientWidth));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const view = preview ?? page;
  const colTracks = parseTracks(view.grid.columns);
  const rowTracks = parseTracks(view.grid.rows);
  const columns = colTracks.length;
  const rows = rowTracks.length;
  // Where the grid sits: inside the page margin, past a strip pinned elsewhere.
  const frame = pageFrame(gap, reserved);
  const colSpans = trackSpans(colTracks, frame.width, gap);
  const rowSpans = trackSpans(rowTracks, frame.height, gap);
  const scale = width / PANEL.width;
  const current = track && track.index < (track.axis === "columns" ? columns : rows) ? track : null;

  const box = (rect: Rect) => {
    const across = extent(colSpans, rect.col, rect.colspan);
    const down = extent(rowSpans, rect.row, rect.rowspan);
    return {
      left: (frame.x + across[0]) * scale,
      top: (frame.y + down[0]) * scale,
      width: across[1] * scale,
      height: down[1] * scale,
      pixels: `${Math.round(across[1])} × ${Math.round(down[1])}`,
    };
  };

  /** A pointer position in panel pixels, from the grid's corner. */
  const panelPoint = (event: { clientX: number; clientY: number }) => {
    const element = canvasRef.current!;
    const bounds = element.getBoundingClientRect();
    const s = element.clientWidth / PANEL.width;
    return {
      x: (event.clientX - bounds.left - element.clientLeft) / s - frame.x,
      y: (event.clientY - bounds.top - element.clientTop) / s - frame.y,
    };
  };

  const cellAt = (point: { x: number; y: number }): Cell => ({
    col: trackAt(colSpans, point.x) + 1,
    row: trackAt(rowSpans, point.y) + 1,
  });

  const showPreview = (next: Page | null) => {
    previewRef.current = next;
    setPreview(next);
  };
  const showBand = (next: Band | null) => {
    bandRef.current = next;
    setBand(next);
  };
  const showDrop = (next: number | null) => {
    dropRef.current = next;
    setDrop(next);
  };

  /**
   * Follow one drag to its end. Everything it needs is taken from this
   * render, which is the page as it was when the drag began.
   */
  const begin = (event: ReactPointerEvent, drag: Drag, cursor: string) => {
    if (event.button !== 0) return;
    event.preventDefault();
    event.stopPropagation();
    canvasRef.current?.focus({ preventScroll: true });
    const origin = page;
    const start = panelPoint(event);
    const startX = event.clientX;
    const startY = event.clientY;
    let moved = drag.kind === "draw";
    setActive(drag);
    document.body.style.cursor = cursor;

    const onMove = (move: PointerEvent) => {
      if (!moved) {
        if (Math.abs(move.clientX - startX) + Math.abs(move.clientY - startY) < DRAG_THRESHOLD)
          return;
        moved = true;
      }
      const point = panelPoint(move);
      switch (drag.kind) {
        case "line": {
          const delta = drag.axis === "columns" ? point.x - start.x : point.y - start.y;
          const tracks = moveLine(
            parseTracks(origin.grid[drag.axis]),
            drag.line,
            delta,
            drag.axis === "columns" ? frame.width : frame.height,
            gap,
          );
          showPreview({
            ...origin,
            grid: { ...origin.grid, [drag.axis]: formatTracks(tracks) },
          });
          break;
        }
        case "move": {
          const cell = cellAt(point);
          // Over another space: the widget goes there, the spaces stay.
          const inside =
            point.x >= 0 &&
            point.y >= 0 &&
            point.x <= frame.width &&
            point.y <= frame.height;
          const target = inside ? spaceAt(origin.widgets, cell, drag.index) : null;
          showDrop(target);
          if (target !== null) {
            const s = canvasRef.current!.clientWidth / PANEL.width;
            setGhost({ x: (point.x + frame.x) * s, y: (point.y + frame.y) * s });
            showPreview(null);
            break;
          }
          setGhost(null);
          const { origin: o } = drag;
          const rect = {
            ...o,
            col: clamp(o.col + cell.col - drag.from.col, 1, columns - o.colspan + 1),
            row: clamp(o.row + cell.row - drag.from.row, 1, rows - o.rowspan + 1),
          };
          // Into another space it does not go: it stays where it last fit.
          if (!collides(rect, origin.widgets, drag.index))
            showPreview(withRect(origin, drag.index, rect));
          break;
        }
        case "span": {
          const cell = cellAt(point);
          const { origin: o } = drag;
          const rect = {
            ...o,
            colspan: clamp(cell.col - o.col + 1, 1, columns - o.col + 1),
            rowspan: clamp(cell.row - o.row + 1, 1, rows - o.row + 1),
          };
          if (!collides(rect, origin.widgets, drag.index))
            showPreview(withRect(origin, drag.index, rect));
          break;
        }
        case "draw": {
          const cell = cellAt(point);
          const rect = {
            col: Math.min(drag.from.col, cell.col),
            row: Math.min(drag.from.row, cell.row),
            colspan: Math.abs(cell.col - drag.from.col) + 1,
            rowspan: Math.abs(cell.row - drag.from.row) + 1,
          };
          showBand({ rect, valid: !collides(rect, origin.widgets) });
          break;
        }
      }
    };

    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      document.body.style.cursor = "";
      setActive(null);
      const target = dropRef.current;
      showDrop(null);
      setGhost(null);
      if (drag.kind === "move" && target !== null) {
        showPreview(null);
        const swapped = swapContents(origin, drag.index, target);
        if (JSON.stringify(swapped) !== JSON.stringify(origin)) {
          onChange(swapped);
          onSelect(target);
        }
        return;
      }
      if (drag.kind === "draw") {
        const drawn = bandRef.current;
        showBand(null);
        if (drawn?.valid) {
          onChange({ ...origin, widgets: [...origin.widgets, { id: "", ...drawn.rect }] });
          onSelect(origin.widgets.length);
        }
        return;
      }
      const next = previewRef.current;
      showPreview(null);
      if (next && JSON.stringify(next) !== JSON.stringify(origin)) onChange(next);
    };

    if (drag.kind === "draw") showBand({ rect: { ...drag.from, colspan: 1, rowspan: 1 }, valid: true });
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  const addSpace = () => {
    const cell = firstFreeCell(page.widgets, columns, rows);
    if (!cell) return;
    onChange({ ...page, widgets: [...page.widgets, { id: "", ...cell }] });
    onSelect(page.widgets.length);
  };

  /** Configure the widget in a space, or pick one when it has none. */
  const open = (index: number) => {
    if (page.widgets[index]?.id) onConfigure(index);
    else onRequestWidget({ index });
  };

  const deleteSpace = (index: number) => {
    onChange({ ...page, widgets: page.widgets.filter((_, i) => i !== index) });
    onSelect(null);
  };

  const copy = (index: number) => {
    const widget = page.widgets[index];
    if (widget?.id) onCopy(clipOf(widget));
  };
  /** Cut takes the space with it: pasting brings back one of the same size. */
  const cut = (index: number) => {
    if (!page.widgets[index]?.id) return;
    copy(index);
    deleteSpace(index);
  };
  const paste = (result: { page: Page; index: number } | null) => {
    if (!result) return false;
    onChange(result.page);
    onSelect(result.index);
    return true;
  };
  const pasteLabel = (key: string) =>
    t(key, { name: clipboard ? nameOf(clipboard.id) : "" });

  const spaceMenu = (index: number): MenuItem[] => {
    const widget = page.widgets[index];
    const remove: MenuItem = {
      label: t("layout.menu_delete_space"),
      icon: "ti:trash",
      danger: true,
      onSelect: () => deleteSpace(index),
    };
    const pasteHere: MenuItem[] = clipboard
      ? [
          {
            label: pasteLabel(widget?.id ? "layout.menu_paste_replace" : "layout.menu_paste"),
            icon: "ti:clipboard",
            onSelect: () => {
              onChange(pasteInto(page, index, clipboard));
              onSelect(index);
            },
          },
        ]
      : [];
    if (!widget?.id)
      return [
        {
          label: t("layout.menu_add_widget"),
          icon: "ti:plus",
          onSelect: () => onRequestWidget({ index }),
        },
        ...pasteHere,
        "separator",
        remove,
      ];
    return [
      {
        label: t("layout.menu_configure", { name: nameOf(widget.id) }),
        icon: "ti:settings",
        onSelect: () => onConfigure(index),
      },
      {
        label: t("layout.menu_change_widget"),
        icon: "ti:replace",
        onSelect: () => onRequestWidget({ index }),
      },
      {
        label: t("layout.menu_clear_widget"),
        icon: "ti:eraser",
        onSelect: () =>
          onChange(
            {
              ...page,
              widgets: page.widgets.map((w, i) =>
                i === index ? { ...w, id: "", variant: null, options: {} } : w,
              ),
            },
          ),
      },
      "separator",
      { label: t("layout.menu_copy"), icon: "ti:copy", onSelect: () => copy(index) },
      { label: t("layout.menu_cut"), icon: "ti:cut", onSelect: () => cut(index) },
      ...pasteHere,
      "separator",
      remove,
    ];
  };

  const cellMenu = (cell: Cell): MenuItem[] => {
    const rect = { ...cell, colspan: 1, rowspan: 1 };
    return [
      {
        label: t("layout.menu_add_widget_here"),
        icon: "ti:plus",
        onSelect: () => onRequestWidget({ cell: rect }),
      },
      {
        label: t("layout.menu_add_space_here"),
        icon: "ti:square-plus",
        onSelect: () => {
          onChange({ ...page, widgets: [...page.widgets, { id: "", ...rect }] });
          onSelect(page.widgets.length);
        },
      },
      ...(clipboard
        ? [
            "separator" as const,
            {
              label: pasteLabel("layout.menu_paste_here"),
              icon: "ti:clipboard",
              onSelect: () => paste(pasteAt(page, clipboard, cell, columns, rows)),
            },
          ]
        : []),
    ];
  };

  const onKey = (event: ReactKeyboardEvent) => {
    if (event.key === "Escape") {
      onSelect(null);
      setTrack(null);
      return;
    }
    // Copy, cut and paste. Paste goes into the selected space, or, with none
    // selected, to the first spot where the copied size fits.
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey) {
      const key = event.key.toLowerCase();
      if (key === "v" && clipboard) {
        event.preventDefault();
        if (selected !== null && page.widgets[selected]) onChange(pasteInto(page, selected, clipboard));
        else paste(pasteFree(page, clipboard, columns, rows));
        return;
      }
      if ((key === "c" || key === "x") && selected !== null) {
        event.preventDefault();
        if (key === "c") copy(selected);
        else cut(selected);
        return;
      }
    }
    const widget = selected === null ? undefined : page.widgets[selected];
    if (selected === null || !widget) return;
    if (event.key === "Enter") {
      event.preventDefault();
      open(selected);
      return;
    }
    if (event.key === "Delete" || event.key === "Backspace") {
      event.preventDefault();
      onChange({ ...page, widgets: page.widgets.filter((_, i) => i !== selected) });
      onSelect(null);
      return;
    }
    const step = (
      { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<
        string,
        [number, number]
      >
    )[event.key];
    if (!step) return;
    event.preventDefault();
    const [dx, dy] = step;
    // Arrows move the space by a cell, or swap widgets with the space in the
    // way; Shift + arrows change its size. A step that cannot be taken shakes
    // the space, so a full page does not look like a dead keyboard.
    const next = stepSpace(page, selected, dx, dy, event.shiftKey, columns, rows);
    if (!next) {
      setBlocked(null);
      requestAnimationFrame(() => setBlocked(selected));
      return;
    }
    onChange(next.page);
    if (next.selected !== selected) onSelect(next.selected);
  };

  const covered = (cell: Cell) =>
    view.widgets.some(
      (w) =>
        cell.col >= w.col &&
        cell.col < w.col + w.colspan &&
        cell.row >= w.row &&
        cell.row < w.row + w.rowspan,
    );
  const freeCells: Cell[] = [];
  for (let row = 1; row <= rows; row += 1)
    for (let col = 1; col <= columns; col += 1)
      if (!covered({ col, row })) freeCells.push({ col, row });

  const trackTools = current && (() => {
    const { axis, index } = current;
    const isColumn = axis === "columns";
    const removal = removeTrackFromPage(page, axis, index);
    const blocked = !removal.ok
      ? removal.reason === "last"
        ? t("layout.last_track")
        : t(isColumn ? "layout.remove_column_blocked" : "layout.remove_row_blocked", {
            name: nameOf(removal.widget.id),
          })
      : undefined;
    return (
      <div className="designer-tools">
        <span className="muted">
          {t(isColumn ? "layout.column_n" : "layout.row_n", { n: index + 1 })}
        </span>
        <button
          className="btn small ghost icon-only"
          type="button"
          title={t(isColumn ? "layout.insert_column_before" : "layout.insert_row_before")}
          onClick={() => {
            onChange(insertTrackInPage(page, axis, index));
            setTrack({ axis, index: index + 1 });
          }}
        >
          <Icon icon={isColumn ? "ti:column-insert-left" : "ti:row-insert-top"} />
        </button>
        <button
          className="btn small ghost icon-only"
          type="button"
          title={t(isColumn ? "layout.insert_column_after" : "layout.insert_row_after")}
          onClick={() => onChange(insertTrackInPage(page, axis, index + 1))}
        >
          <Icon icon={isColumn ? "ti:column-insert-right" : "ti:row-insert-bottom"} />
        </button>
        <button
          className="btn small ghost icon-only danger"
          type="button"
          disabled={!removal.ok}
          title={blocked ?? t(isColumn ? "layout.remove_column" : "layout.remove_row")}
          onClick={() => {
            if (!removal.ok) return;
            onChange(removal.page);
            setTrack(null);
            if (selected !== null && selected >= removal.page.widgets.length) onSelect(null);
          }}
        >
          <Icon icon={isColumn ? "ti:column-remove" : "ti:row-remove"} />
        </button>
        <span className="sep" />
      </div>
    );
  })();

  const freeCell = firstFreeCell(page.widgets, columns, rows);
  const widgetSlot = slotForNewWidget(page.widgets, selected, columns, rows);

  /** One ruler: a segment per track, and a handle on every inner line. */
  const ruler = (axis: Axis) => {
    const isColumn = axis === "columns";
    const tracks = isColumn ? colTracks : rowTracks;
    const spans = isColumn ? colSpans : rowSpans;
    return (
      <div className={`ruler ${isColumn ? "ruler-x" : "ruler-y"}`}>
        {spans.map(([start, size], index) => {
          const length = size * scale;
          const label = shortLabel(tracks[index]);
          const pixels = Math.round(size);
          const chosen = current?.axis === axis && current.index === index;
          return (
            <button
              key={index}
              type="button"
              className={`ruler-seg ${chosen ? "selected" : ""}`}
              style={
                isColumn
                  ? { left: (frame.x + start) * scale, width: length }
                  : { top: (frame.y + start) * scale, height: length }
              }
              title={t("layout.ruler_track", { size: label, px: pixels })}
              onClick={() => {
                setTrack(chosen ? null : { axis, index });
                canvasRef.current?.focus({ preventScroll: true });
              }}
            >
              {isColumn ? (
                length >= 80 ? (
                  <>
                    {label} <span className="muted">· {pixels}</span>
                  </>
                ) : length >= 34 ? (
                  label
                ) : null
              ) : length >= 34 ? (
                <>
                  {label}
                  <span className="muted">{pixels}</span>
                </>
              ) : null}
            </button>
          );
        })}
        {spans.slice(1).map(([start], k) => {
          const line = k + 1;
          const at = ((isColumn ? frame.x : frame.y) + start - gap / 2) * scale;
          const dragging = active?.kind === "line" && active.axis === axis && active.line === line;
          return (
            <div
              key={`line-${line}`}
              className={`ruler-line ${dragging ? "active" : ""}`}
              style={isColumn ? { left: at } : { top: at }}
              onPointerDown={(e) =>
                begin(e, { kind: "line", axis, line }, isColumn ? "col-resize" : "row-resize")
              }
            />
          );
        })}
      </div>
    );
  };

  return (
    <div className="card designer">
      <header>
        <h3>{t("layout.preview")}</h3>
        <span className="muted">
          {columns} × {rows}
        </span>
        <div className="spacer" />
        {trackTools}
        <div className="designer-tools">
          <button
            className="btn small"
            type="button"
            onClick={() => onChange(insertTrackInPage(page, "columns", columns))}
          >
            <Icon icon="ti:column-insert-right" /> {t("layout.add_column")}
          </button>
          <button
            className="btn small"
            type="button"
            onClick={() => onChange(insertTrackInPage(page, "rows", rows))}
          >
            <Icon icon="ti:row-insert-bottom" /> {t("layout.add_row")}
          </button>
          <button
            className="btn small"
            type="button"
            disabled={!freeCell}
            title={freeCell ? undefined : t("layout.no_free_cell")}
            onClick={addSpace}
          >
            <Icon icon="ti:square-plus" /> {t("layout.add_space")}
          </button>
          <button
            className="btn small"
            type="button"
            disabled={!widgetSlot}
            title={widgetSlot ? t("layout.add_widget_help") : t("layout.no_free_cell")}
            onClick={() => widgetSlot && onRequestWidget(widgetSlot)}
          >
            <Icon icon="ti:layout-grid-add" /> {t("layout.add_widget_button")}
          </button>
          <span className="sep" />
          <button
            className="btn small ghost icon-only"
            type="button"
            title={t("layout.undo")}
            disabled={!canUndo}
            onClick={onUndo}
          >
            <Icon icon="ti:arrow-back-up" />
          </button>
          <button
            className="btn small ghost icon-only"
            type="button"
            title={t("layout.redo")}
            disabled={!canRedo}
            onClick={onRedo}
          >
            <Icon icon="ti:arrow-forward-up" />
          </button>
        </div>
      </header>

      <div className="designer-frame">
        <div />
        {ruler("columns")}
        {ruler("rows")}
        <div
          ref={canvasRef}
          className="designer-canvas"
          tabIndex={0}
          onKeyDown={onKey}
          onPointerDown={(e) => {
            // The margin and the gaps: a click there lets go of the selection.
            if (e.target === e.currentTarget) {
              onSelect(null);
              setTrack(null);
            }
          }}
        >
          {current && (
            <div
              className="track-band"
              style={
                current.axis === "columns"
                  ? {
                      left: (frame.x + colSpans[current.index][0]) * scale,
                      width: colSpans[current.index][1] * scale,
                      top: frame.y * scale,
                      height: frame.height * scale,
                    }
                  : {
                      top: (frame.y + rowSpans[current.index][0]) * scale,
                      height: rowSpans[current.index][1] * scale,
                      left: frame.x * scale,
                      width: frame.width * scale,
                    }
              }
            />
          )}

          {reserved && (
            <div
              className={`pin-strip ${reserved.edge === "left" || reserved.edge === "right" ? "upright" : ""}`}
              style={pinStrip(reserved, gap, scale)}
              title={reserved.label}
            >
              <Icon icon="ti:pinned" />
              <span>{reserved.label}</span>
            </div>
          )}

          {freeCells.map((cell) => (
            <div
              key={`free-${cell.col}-${cell.row}`}
              className="cell-free"
              style={box({ ...cell, colspan: 1, rowspan: 1 })}
              title={t("layout.free_cell")}
              onPointerDown={(e) => {
                onSelect(null);
                begin(e, { kind: "draw", from: cell }, "crosshair");
              }}
              onContextMenu={(e) => {
                e.preventDefault();
                setTrack(null);
                setMenu({ x: e.clientX, y: e.clientY, items: cellMenu(cell) });
              }}
            >
              <Icon icon="ti:plus" />
            </div>
          ))}

          {view.widgets.map((widget, index) => {
            const place = box(widget);
            const empty = widget.id === "";
            const invalid =
              !insideGrid(widget, columns, rows) || collides(widget, view.widgets, index);
            const right = widget.col + widget.colspan - 1;
            const bottom = widget.row + widget.rowspan - 1;
            const edge = (side: string, axis: Axis, line: number, max: number) =>
              line >= 1 && line < max ? (
                <div
                  className={`space-edge ${side} ${
                    active?.kind === "line" && active.axis === axis && active.line === line
                      ? "active"
                      : ""
                  }`}
                  onPointerDown={(e) => {
                    onSelect(index);
                    begin(e, { kind: "line", axis, line }, axis === "columns" ? "col-resize" : "row-resize");
                  }}
                />
              ) : null;
            const narrow = place.width < 56 && place.height > place.width;
            return (
              <div
                key={index}
                className={[
                  "space",
                  selected === index ? "selected" : "",
                  empty ? "empty" : "",
                  invalid ? "invalid" : "",
                  narrow ? "narrow" : "",
                  active && "index" in active && active.index === index ? "dragging" : "",
                  drop === index ? "drop-target" : "",
                  blocked === index ? "blocked" : "",
                ].join(" ")}
                onAnimationEnd={() => setBlocked(null)}
                style={{ left: place.left, top: place.top, width: place.width, height: place.height }}
                title={invalid ? t("layout.out_of_grid") : undefined}
                onPointerDown={(e) => {
                  onSelect(index);
                  setTrack(null);
                  begin(e, { kind: "move", index, from: cellAt(panelPoint(e)), origin: widget }, "grabbing");
                }}
                onDoubleClick={() => open(index)}
                onContextMenu={(e) => {
                  e.preventDefault();
                  onSelect(index);
                  setTrack(null);
                  setMenu({ x: e.clientX, y: e.clientY, items: spaceMenu(index) });
                }}
              >
                <span className="space-name">
                  {empty ? t("layout.empty_space") : nameOf(widget.id)}
                  {widget.variant ? ` · ${widget.variant}` : ""}
                </span>
                {!narrow && <span className="space-size">{place.pixels}</span>}
                {widget.pinned && (
                  <span
                    className={`space-pin ${pinIndex === index ? "" : "inactive"}`}
                    title={t(pinIndex === index ? "layout.pinned" : "layout.pin_inactive")}
                  >
                    <Icon icon={pinIndex === index ? "ti:pinned" : "ti:pinned-off"} />
                    {!narrow && (
                      <span>{t(pinIndex === index ? "layout.pinned" : "layout.pin_inactive")}</span>
                    )}
                  </span>
                )}
                {drop === index && (
                  <span className="drop-label">
                    {t(empty ? "layout.drop_move" : "layout.drop_swap")}
                  </span>
                )}
                {edge("left", "columns", widget.col - 1, columns)}
                {edge("right", "columns", right, columns)}
                {edge("top", "rows", widget.row - 1, rows)}
                {edge("bottom", "rows", bottom, rows)}
                <div
                  className="space-corner"
                  title={t("layout.corner_help")}
                  onPointerDown={(e) => {
                    onSelect(index);
                    begin(e, { kind: "span", index, origin: widget }, "nwse-resize");
                  }}
                />
              </div>
            );
          })}

          {band && (
            <div className={`band ${band.valid ? "" : "invalid"}`} style={box(band.rect)} />
          )}

          {ghost && active?.kind === "move" && (
            <div className="drag-ghost" style={{ left: ghost.x, top: ghost.y }}>
              {page.widgets[active.index]?.id
                ? nameOf(page.widgets[active.index].id)
                : t("layout.empty_space")}
            </div>
          )}
        </div>
      </div>
      <div className="hint">{t("layout.preview_help")}</div>
      {menu && <ContextMenu x={menu.x} y={menu.y} items={menu.items} onClose={closeMenu} />}
    </div>
  );
}
