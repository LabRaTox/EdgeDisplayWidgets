import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { API_BASE } from "../api/client";
import {
  type Clip,
  type WidgetSlot,
  findPin,
  movePage,
  pinEdgeOn,
  pinThickness,
} from "../lib/gridTracks";
import { pick } from "../lib/localized";
import { useDraft } from "../lib/useDraft";
import { useStore } from "../store";
import type { Page, WidgetPlacement } from "../types";
import { ContextMenu, type MenuItem } from "./ContextMenu";
import { Icon } from "./Icon";
import { LayoutDesigner } from "./LayoutDesigner";
import { SaveBar } from "./SaveBar";
import { WidgetConfigDialog } from "./WidgetConfigDialog";
import { WidgetPicker } from "./WidgetPicker";

/**
 * A space given another widget: the new one starts with its defaults, and
 * that includes not being pinned.
 */
function withWidget(w: WidgetPlacement, id: string): WidgetPlacement {
  const { pinned: _pinned, ...rest } = w;
  return { ...rest, id, variant: null, options: {} };
}

const pageName = (page: Page) => page.title || page.id;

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
  const widgetMeta = useStore((s) => s.widgetMeta);
  // The name a person knows the widget by; the id stays in the config. A
  // widget that is not installed (any more) has no name and shows its id.
  const nameOf = (id: string) => pick(widgetMeta[id]?.name, id);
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
  // A widget being picked for a slot; `configure` reopens that space's
  // dialog afterwards when the pick was asked for from inside it.
  const [picker, setPicker] = useState<{ slot: WidgetSlot; configure: boolean } | null>(null);
  const [configure, setConfigure] = useState<number | null>(null);
  // A copied widget. It stays when another page is opened, so a widget can
  // be taken to another page with its settings.
  const [clipboard, setClipboard] = useState<Clip | null>(null);
  const [tabMenu, setTabMenu] = useState<{ x: number; y: number; items: MenuItem[] } | null>(null);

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

  /** Put a picked widget into its slot. A new widget starts with its defaults. */
  const placeWidget = (slot: WidgetSlot, id: string): number => {
    if ("index" in slot) {
      editWidget(slot.index, (w) => (w.id === id ? w : withWidget(w, id)));
      return slot.index;
    }
    editPage((p) => ({ ...p, widgets: [...p.widgets, { id, ...slot.cell }] }));
    return page.widgets.length;
  };

  const openPage = (index: number) => {
    setPageIndex(index);
    setSelected(null);
    setConfigure(null);
    setPicker(null);
  };

  /** Move a page in the order the kiosk swipes through; the first is the start page. */
  const shiftPage = (from: number, to: number) => {
    if (to < 0 || to >= draft.length) return;
    change((pages) => movePage(pages, from, to));
    openPage(to);
  };

  const pageMenu = (index: number): MenuItem[] => [
    {
      label: t("layout.page_move_left"),
      icon: "ti:chevron-left",
      disabled: index === 0,
      onSelect: () => shiftPage(index, index - 1),
    },
    {
      label: t("layout.page_move_right"),
      icon: "ti:chevron-right",
      disabled: index === draft.length - 1,
      onSelect: () => shiftPage(index, index + 1),
    },
    {
      label: t("layout.page_move_first"),
      icon: "ti:home",
      disabled: index === 0,
      onSelect: () => shiftPage(index, 0),
    },
  ];

  const pickerTarget =
    picker && "index" in picker.slot ? page.widgets[picker.slot.index] : undefined;
  const configured = configure !== null ? page.widgets[configure] : undefined;

  /*
   * The pinned strip, as the display will draw it. On its own page it is a space
   * like any other, marked; every other page is designed in what it leaves.
   */
  const pin = findPin(draft);
  const pinHere = pin !== null && pin.page === Math.min(pageIndex, draft.length - 1);
  const reserved =
    pin && !pinHere
      ? {
          edge: pin.edge,
          thickness: pinThickness(draft, pin, gap),
          label: t("layout.pin_band", {
            name: nameOf(pin.placement.id),
            page: pageName(draft[pin.page]!),
          }),
        }
      : null;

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
            onClick={() => openPage(index)}
            onContextMenu={(e) => {
              e.preventDefault();
              setTabMenu({ x: e.clientX, y: e.clientY, items: pageMenu(index) });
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
            className="btn small ghost icon-only"
            type="button"
            title={t("layout.page_move_left")}
            aria-label={t("layout.page_move_left")}
            disabled={pageIndex === 0}
            onClick={() => shiftPage(pageIndex, pageIndex - 1)}
          >
            <Icon icon="ti:chevron-left" />
          </button>
          <button
            className="btn small ghost icon-only"
            type="button"
            title={t("layout.page_move_right")}
            aria-label={t("layout.page_move_right")}
            disabled={pageIndex === draft.length - 1}
            onClick={() => shiftPage(pageIndex, pageIndex + 1)}
          >
            <Icon icon="ti:chevron-right" />
          </button>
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
        reserved={reserved}
        pinIndex={pinHere ? pin!.index : null}
        selected={selected}
        onSelect={setSelected}
        onChange={(next) => editPage(() => next)}
        nameOf={nameOf}
        onConfigure={(index) => {
          setSelected(index);
          setConfigure(index);
        }}
        onRequestWidget={(slot) => setPicker({ slot, configure: false })}
        clipboard={clipboard}
        onCopy={setClipboard}
        canUndo={past.current.length > 0}
        canRedo={future.current.length > 0}
        onUndo={undo}
        onRedo={redo}
      />

      {configured && configure !== null && (
        <WidgetConfigDialog
          key={`${pageIndex}-${configure}-${configured.id}`}
          placement={configured}
          pin={{
            edge: pinEdgeOn(page, configured),
            elsewhere:
              pin && !(pinHere && pin.index === configure)
                ? { name: nameOf(pin.placement.id), page: pageName(draft[pin.page]!) }
                : null,
          }}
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

      {tabMenu && (
        <ContextMenu x={tabMenu.x} y={tabMenu.y} items={tabMenu.items} onClose={() => setTabMenu(null)} />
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

function uniqueId(pages: Page[], base: string): string {
  const taken = new Set(pages.map((p) => p.id));
  if (!taken.has(base)) return base;
  for (let n = 2; ; n += 1) {
    const candidate = `${base}-${n}`;
    if (!taken.has(candidate)) return candidate;
  }
}
