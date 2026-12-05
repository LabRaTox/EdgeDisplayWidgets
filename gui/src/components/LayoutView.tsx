import { Fragment, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { API_BASE } from "../api/client";
import { type WidgetSlot, parseTracks, slotForNewWidget } from "../lib/gridTracks";
import { pick } from "../lib/localized";
import { useDraft } from "../lib/useDraft";
import { useStore } from "../store";
import type { Page, WidgetPlacement } from "../types";
import { Icon } from "./Icon";
import { LayoutDesigner } from "./LayoutDesigner";
import { SaveBar } from "./SaveBar";
import { VariantPicker, WidgetConfigDialog } from "./WidgetConfigDialog";
import { WidgetPicker } from "./WidgetPicker";

/** The kiosk's default page gap, used until the theme says otherwise. */
const DEFAULT_GAP = 8;

/**
 * The theme's `--gap`, which the kiosk uses as the page margin and the space
 * between tiles. Read from the theme's stylesheet, as the kiosk does, so the
 * designer draws the spaces at the size the panel shows them.
 */
function useThemeGap(theme: string | undefined): number {
  const [gap, setGap] = useState(DEFAULT_GAP);
  useEffect(() => {
    if (!theme) return;
    let live = true;
    fetch(`${API_BASE}/css/themes/${encodeURIComponent(theme)}.css`)
      .then((response) => (response.ok ? response.text() : ""))
      .then((css) => {
        const match = /--gap:\s*(\d+(?:\.\d+)?)px/.exec(css);
        if (live) setGap(match ? Number(match[1]) : DEFAULT_GAP);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [theme]);
  return gap;
}

/** Whether the widgets list is open, remembered per window between visits. */
const LIST_OPEN_KEY = "edgedash.layout.widgetsListOpen";

function readListOpen(): boolean {
  try {
    return window.localStorage.getItem(LIST_OPEN_KEY) === "1";
  } catch {
    return false;
  }
}

function writeListOpen(open: boolean): void {
  try {
    window.localStorage.setItem(LIST_OPEN_KEY, open ? "1" : "0");
  } catch {
    // Storage can be off; the list then just starts closed next time.
  }
}

/**
 * Pages and their widget placement.
 *
 * The designer is a placeholder, not a live preview: it shows the
 * *structure*, with no data competing for attention, drawn to the panel's own
 * scale so a layout that looks balanced here is balanced on the panel.
 */
export function LayoutView() {
  const { t } = useTranslation();
  const settings = useStore((s) => s.settings);
  const widgets = useStore((s) => s.widgets);
  const widgetMeta = useStore((s) => s.widgetMeta);
  // The name a person knows the widget by; the id stays in the config. A
  // widget that is not installed (any more) has no name and shows its id.
  const nameOf = (id: string) => pick(widgetMeta[id]?.name, id);
  const widgetVariants = useStore((s) => s.widgetVariants);
  const widgetOptions = useStore((s) => s.widgetOptions);
  const saveSettings = useStore((s) => s.saveSettings);
  const refreshWidgets = useStore((s) => s.refreshWidgets);

  // Fresh lists each time the editor opens: a widget installed since the
  // window started, or a module that has answered since, brings new options.
  useEffect(() => {
    void refreshWidgets();
  }, [refreshWidgets]);

  const { draft, dirty, state, edit, reset, save } = useDraft(
    settings ? settings.pages : null,
  );
  const [pageIndex, setPageIndex] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const gap = useThemeGap(settings?.default_theme);
  // The list under the design: closed by default, the design does most of it.
  const [listOpen, setListOpen] = useState(readListOpen);
  // A widget being picked for a slot; `configure` reopens that space's
  // dialog afterwards when the pick was asked for from inside it.
  const [picker, setPicker] = useState<{ slot: WidgetSlot; configure: boolean } | null>(null);
  const [configure, setConfigure] = useState<number | null>(null);

  /*
   * Undo and redo, over all pages at once. Every change goes through
   * `change`, which keeps the draft as it was. Typing in one field is one
   * step, not one per key: a change with the same `key` within a second of
   * the last one is folded into it.
   */
  const past = useRef<Page[][]>([]);
  const future = useRef<Page[][]>([]);
  const lastKey = useRef<{ key: string; at: number } | null>(null);

  const change = (update: (pages: Page[]) => Page[], key?: string) => {
    const now = Date.now();
    const folded =
      key !== undefined && lastKey.current?.key === key && now - lastKey.current.at < 1000;
    lastKey.current = key === undefined ? null : { key, at: now };
    if (!folded && draft) {
      past.current = [...past.current.slice(-99), draft];
      future.current = [];
    }
    edit(update);
  };

  const travel = (from: typeof past, to: typeof past) => {
    const target = from.current.at(-1);
    if (!target || !draft) return;
    from.current = from.current.slice(0, -1);
    to.current = [...to.current, draft];
    lastKey.current = null;
    edit(() => target);
    setPageIndex((index) => Math.min(index, target.length - 1));
    setSelected((index) =>
      index !== null && index < (target[Math.min(pageIndex, target.length - 1)]?.widgets.length ?? 0)
        ? index
        : null,
    );
  };
  const undo = () => travel(past, future);
  const redo = () => travel(future, past);

  // Ctrl+Z and Ctrl+Shift+Z / Ctrl+Y, except in a text field, which keeps
  // its own undo for what is being typed.
  const keys = useRef({ undo, redo });
  keys.current = { undo, redo };
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable))
        return;
      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey) {
        event.preventDefault();
        keys.current.undo();
      } else if ((key === "z" && event.shiftKey) || key === "y") {
        event.preventDefault();
        keys.current.redo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // The selected tile's id, and whether one of its lists still waits for its
  // module. Right after installing, the module has not answered yet; asking
  // again every few seconds fills the list as soon as it has, instead of
  // leaving an empty select until the window is reopened.
  const selectedId =
    draft && selected !== null
      ? draft[Math.min(pageIndex, draft.length - 1)]?.widgets[selected]?.id ?? null
      : null;
  const waiting =
    selectedId !== null &&
    (widgetOptions[selectedId] ?? []).some(
      (field) => field.options_source && (field.options ?? []).length <= 1,
    );
  useEffect(() => {
    if (!waiting) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      tries += 1;
      void refreshWidgets();
      if (tries >= 20) window.clearInterval(timer);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [waiting, refreshWidgets]);

  if (!draft) return null;
  const page = draft[Math.min(pageIndex, draft.length - 1)];
  if (!page) return null;

  const columns = parseTracks(page.grid.columns).length;
  const rows = parseTracks(page.grid.rows).length;

  const editPage = (update: (current: Page) => Page, key?: string) =>
    change((pages) => pages.map((p, i) => (i === pageIndex ? update(p) : p)), key);

  const editWidget = (
    index: number,
    update: (w: WidgetPlacement) => WidgetPlacement,
    key?: string,
  ) =>
    editPage(
      (p) => ({
        ...p,
        widgets: p.widgets.map((w, i) => (i === index ? update(w) : w)),
      }),
      key,
    );

  const sortedWidgets = [...widgets].sort((a, b) => nameOf(a).localeCompare(nameOf(b)));

  /** Put a picked widget into its slot. A new widget starts with its defaults. */
  const placeWidget = (slot: WidgetSlot, id: string): number => {
    if ("index" in slot) {
      editWidget(slot.index, (w) => (w.id === id ? w : { ...w, id, variant: null, options: {} }));
      return slot.index;
    }
    editPage((p) => ({ ...p, widgets: [...p.widgets, { id, ...slot.cell }] }));
    return page.widgets.length;
  };

  const newWidgetSlot = slotForNewWidget(page.widgets, selected, columns, rows);
  const pickerTarget =
    picker && "index" in picker.slot ? page.widgets[picker.slot.index] : undefined;
  const configured = configure !== null ? page.widgets[configure] : undefined;

  return (
    <div className="view">
      <div className="view-head">
        <h2>{t("layout.title")}</h2>
        <p>{t("layout.help")}</p>
      </div>

      <div className="tabs">
        {draft.map((entry, index) => (
          <button
            // The index, not the id: the id is edited right here and may
            // be a duplicate for a moment.
            key={index}
            type="button"
            className={index === pageIndex ? "active" : ""}
            onClick={() => {
              setPageIndex(index);
              setSelected(null);
              setConfigure(null);
              setPicker(null);
            }}
          >
            {entry.title || entry.id}
          </button>
        ))}
        <button
          className="btn small"
          type="button"
          onClick={() => {
            const id = uniqueId(draft, "page");
            change((pages) => [
              ...pages,
              {
                id,
                title: id,
                grid: { columns: "1fr 1fr", rows: "1fr 1fr", areas: [] },
                widgets: [],
              },
            ]);
            setPageIndex(draft.length);
            setSelected(null);
          }}
        >
          + {t("layout.new_page")}
        </button>
      </div>

      <div className="card">
        <header>
          <h3>{page.title || page.id}</h3>
          <div className="spacer" />
          <button
            className="btn small danger"
            type="button"
            disabled={draft.length <= 1}
            title={draft.length <= 1 ? t("layout.last_page") : undefined}
            onClick={() => {
              if (!confirm(t("layout.delete_page_confirm", { name: page.title || page.id })))
                return;
              change((pages) => pages.filter((_, i) => i !== pageIndex));
              setPageIndex(Math.max(0, pageIndex - 1));
              setSelected(null);
            }}
          >
            {t("layout.delete_page")}
          </button>
        </header>

        <div className="card-body">
          <div className="row">
            <label htmlFor="page-id">{t("layout.page_id")}</label>
            <div className="control">
              <input
                id="page-id"
                value={page.id}
                onChange={(e) => editPage((p) => ({ ...p, id: e.target.value }), "page-id")}
              />
              {draft.filter((p) => p.id === page.id).length > 1 && (
                <div className="hint" style={{ color: "var(--danger)" }}>
                  {t("layout.duplicate_id")}
                </div>
              )}
            </div>
          </div>

          <div className="row">
            <label htmlFor="page-title">{t("layout.page_title")}</label>
            <div className="control">
              <input
                id="page-title"
                value={page.title}
                onChange={(e) => editPage((p) => ({ ...p, title: e.target.value }), "page-title")}
              />
            </div>
          </div>

          <div className="row">
            <label htmlFor="page-cols">{t("layout.columns")}</label>
            <div className="control">
              <input
                id="page-cols"
                value={page.grid.columns}
                onChange={(e) =>
                  editPage(
                    (p) => ({ ...p, grid: { ...p.grid, columns: e.target.value } }),
                    "page-columns",
                  )
                }
              />
            </div>
          </div>

          <div className="row">
            <label htmlFor="page-rows">{t("layout.rows")}</label>
            <div className="control">
              <input
                id="page-rows"
                value={page.grid.rows}
                onChange={(e) =>
                  editPage(
                    (p) => ({ ...p, grid: { ...p.grid, rows: e.target.value } }),
                    "page-rows",
                  )
                }
              />
            </div>
          </div>
        </div>
      </div>

      <LayoutDesigner
        page={page}
        gap={gap}
        selected={selected}
        onSelect={setSelected}
        onChange={(next) => editPage(() => next)}
        nameOf={nameOf}
        onConfigure={(index) => {
          setSelected(index);
          setConfigure(index);
        }}
        onRequestWidget={(slot) => setPicker({ slot, configure: false })}
        canUndo={past.current.length > 0}
        canRedo={future.current.length > 0}
        onUndo={undo}
        onRedo={redo}
      />

      <div className={`card ${listOpen ? "" : "collapsed"}`}>
        <header>
          <button
            type="button"
            className="card-toggle"
            aria-expanded={listOpen}
            onClick={() => {
              writeListOpen(!listOpen);
              setListOpen(!listOpen);
            }}
          >
            <Icon icon={listOpen ? "ti:chevron-down" : "ti:chevron-right"} />
            <h3>{t("layout.widgets")}</h3>
            <span className="muted">
              {t("layout.space_count", { count: page.widgets.length })}
            </span>
          </button>
          <div className="spacer" />
          {listOpen && (
            <button
              type="button"
              className="btn small"
              disabled={!newWidgetSlot}
              title={newWidgetSlot ? t("layout.add_widget_help") : t("layout.no_free_cell")}
              onClick={() =>
                newWidgetSlot && setPicker({ slot: newWidgetSlot, configure: false })
              }
            >
              <Icon icon="ti:layout-grid-add" /> {t("layout.add_widget")}
            </button>
          )}
        </header>

        <div className="card-body">
          {page.widgets.length === 0 && <div className="hint">{t("modules.list_empty")}</div>}
          {page.widgets.some((w) => w.id === "") && (
            <div className="hint">{t("layout.empty_space_help")}</div>
          )}
          {page.widgets.map((widget, index) => (
            <Fragment key={index}>
            <div className={`row ${index === selected ? "row-selected" : ""}`}>
              <label className="inline">
                {/* Which widget fills this space. A new space starts empty,
                    and changing the widget drops the old one's variant and
                    options, which belonged to it. */}
                <select
                  value={widget.id}
                  title={t("layout.widget_pick")}
                  style={{ width: 190 }}
                  onFocus={() => setSelected(index)}
                  onChange={(e) => {
                    const id = e.target.value;
                    editWidget(index, (w) => ({ ...w, id, variant: null, options: {} }));
                    setSelected(index);
                  }}
                >
                  <option value="">{t("layout.empty_space")}</option>
                  {sortedWidgets.map((id) => (
                    <option key={id} value={id}>
                      {nameOf(id)}
                    </option>
                  ))}
                  {widget.id !== "" && !widgets.includes(widget.id) && (
                    <option value={widget.id}>
                      {t("layout.not_installed", { name: widget.id })}
                    </option>
                  )}
                </select>
                {/* The tile's options and its plugin's settings live in the
                    Configure dialog, the same one the design opens. */}
                {widget.id !== "" && (
                  <button
                    className="btn small ghost icon-only"
                    type="button"
                    title={t("layout.menu_configure", { name: nameOf(widget.id) })}
                    onClick={() => {
                      setSelected(index);
                      setConfigure(index);
                    }}
                  >
                    <Icon icon="ti:settings" />
                  </button>
                )}
              </label>
              <div className="control inline" style={{ flexWrap: "wrap" }}>
                <NumberBox
                  label={t("layout.col")}
                  value={widget.col}
                  min={1}
                  max={columns}
                  onChange={(v) => editWidget(index, (w) => ({ ...w, col: v }), `${index}-col`)}
                />
                <NumberBox
                  label={t("layout.row")}
                  value={widget.row}
                  min={1}
                  max={rows}
                  onChange={(v) => editWidget(index, (w) => ({ ...w, row: v }), `${index}-row`)}
                />
                {/* Arrows rather than words: five labelled fields and the
                    variant only fit on one line this way. The meaning is in
                    the tooltip. */}
                <NumberBox
                  label="↔"
                  title={t("layout.colspan")}
                  value={widget.colspan}
                  min={1}
                  max={columns}
                  onChange={(v) => editWidget(index, (w) => ({ ...w, colspan: v }), `${index}-colspan`)}
                />
                <NumberBox
                  label="↕"
                  title={t("layout.rowspan")}
                  value={widget.rowspan}
                  min={1}
                  max={rows}
                  onChange={(v) => editWidget(index, (w) => ({ ...w, rowspan: v }), `${index}-rowspan`)}
                />
                <VariantPicker
                  value={widget.variant ?? ""}
                  options={widgetVariants[widget.id] ?? []}
                  onChange={(value) =>
                    editWidget(index, (w) => ({ ...w, variant: value || null }))
                  }
                />
                <button
                  className="btn small ghost"
                  type="button"
                  title={t("common.remove")}
                  onClick={() => {
                    editPage((p) => ({
                      ...p,
                      widgets: p.widgets.filter((_, i) => i !== index),
                    }));
                    setSelected(null);
                  }}
                >
                  ✕
                </button>
              </div>
            </div>
            </Fragment>
          ))}
        </div>
      </div>

      {configured && configure !== null && (
        <WidgetConfigDialog
          key={`${pageIndex}-${configure}-${configured.id}`}
          placement={configured}
          onEdit={(update, key) =>
            editWidget(configure, update, key === undefined ? undefined : `${configure}-${key}`)
          }
          onChangeWidget={() => {
            setPicker({ slot: { index: configure }, configure: true });
            setConfigure(null);
          }}
          onClose={() => setConfigure(null)}
        />
      )}

      {picker && (
        <WidgetPicker
          title={t(pickerTarget?.id ? "layout.change_widget" : "layout.add_widget")}
          current={pickerTarget?.id || undefined}
          onPage={new Set(page.widgets.map((w) => w.id).filter(Boolean))}
          onPick={(id) => {
            const index = placeWidget(picker.slot, id);
            setSelected(index);
            if (picker.configure) setConfigure(index);
            setPicker(null);
          }}
          onClose={() => {
            // Backing out of a change asked for inside the dialog returns to it.
            if (picker.configure && "index" in picker.slot) setConfigure(picker.slot.index);
            setPicker(null);
          }}
        />
      )}

      <SaveBar
        dirty={dirty}
        state={state}
        onReset={() => {
          past.current = [];
          future.current = [];
          reset();
        }}
        onSave={() =>
          void save((pages: Page[]) =>
            // `area` is the legacy placement format; the backend resolves it
            // into col/row on load, and sending it back would override the
            // numbers just edited here.
            saveSettings({
              pages: pages.map((p) => ({
                ...p,
                grid: { ...p.grid, areas: [] },
                widgets: p.widgets.map(({ area: _area, ...rest }) => rest),
              })),
            }),
          )
        }
      />
    </div>
  );
}

function NumberBox({
  label,
  title,
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  /** Spelt-out meaning, for the labels that are only an arrow. */
  title?: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  return (
    <label className="inline" style={{ gap: 4 }} title={title}>
      <span className="muted">{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        value={value}
        style={{ width: 68 }}
        onChange={(e) => onChange(Math.max(min, Number(e.target.value) || min))}
      />
    </label>
  );
}

function uniqueId(pages: Page[], base: string): string {
  const taken = new Set(pages.map((p) => p.id));
  if (!taken.has(base)) return base;
  for (let n = 2; ; n += 1) {
    const candidate = `${base}-${n}`;
    if (!taken.has(candidate)) return candidate;
  }
}
