/**
 * Central state of the settings window.
 *
 * The canonical copy of the configuration lives in the backend, so this store
 * mirrors rather than owns it: every view edits a local draft and posts it,
 * and whatever comes back (from the response or from the `settings` frame on
 * the socket) replaces the mirror. That matters because this window is not
 * the only writer: the backend also rewrites the config when someone edits
 * the YAML and reloads, and a second window would write it too.
 */

import { create } from "zustand";

import { api, inApp, startDashboard, waitForBackend } from "./api/client";
import i18n, { loadDashboardStrings } from "./i18n";
import type {
  QuickActionsConfig,
  SettingField,
  Settings,
  ThemeMeta,
  UpdateStatus,
  View,
  WidgetMeta,
} from "./types";

interface StoreState {
  /** False until the first successful load. Views show nothing before that. */
  ready: boolean;
  /** True while the services are being started on our behalf. */
  starting: boolean;
  online: boolean;
  version: string;
  view: View;

  settings: Settings | null;
  schemas: Record<string, SettingField[]>;
  themes: string[];
  /** Per theme: name and origin, for labelling installed ones. */
  themeMeta: Record<string, ThemeMeta>;
  widgets: string[];
  widgetOptions: Record<string, SettingField[]>;
  /** Per widget: name, summary, category and modules, for the widget page. */
  widgetMeta: Record<string, WidgetMeta>;
  /** Per widget: the display variants it offers, if any. */
  widgetVariants: Record<string, string[]>;
  quickActions: QuickActionsConfig | null;

  /** New versions; null until a backend that knows of them has answered. */
  update: UpdateStatus | null;
  /** Whether the dialog with what is new is open. */
  updateDialog: boolean;

  /** Last load error, so the banner can say what actually went wrong. */
  error: string | null;

  /** `afterStart` guards the one retry that follows starting the services. */
  load: (afterStart?: boolean) => Promise<void>;
  setView: (view: View) => void;
  setOnline: (online: boolean) => void;
  /** Adopt settings the backend announced (saved elsewhere). */
  adoptSettings: (settings: Settings) => void;
  /** Post a partial settings object and adopt the result. */
  saveSettings: (patch: Record<string, unknown>) => Promise<void>;
  saveQuickActions: (config: QuickActionsConfig) => Promise<void>;
  /**
   * Fetch the widget list and its options again. Some option lists only the
   * module knows (the providers an AI-usage module reports), and they are
   * empty until the module has answered once.
   */
  refreshWidgets: () => Promise<void>;
  /** False when nobody answered; the last known state then stays. */
  refreshUpdate: () => Promise<boolean>;
}

export const useStore = create<StoreState>((set, get) => ({
  ready: false,
  starting: false,
  online: false,
  version: "",
  view: "theme",

  settings: null,
  schemas: {},
  themes: [],
  themeMeta: {},
  widgets: [],
  widgetOptions: {},
  widgetMeta: {},
  widgetVariants: {},
  quickActions: null,
  update: null,
  updateDialog: false,
  error: null,

  load(afterStart = false) {
    // The first load and the socket's "back online" both ask for one at
    // startup. Two parallel loads could end with the slower, failed one
    // marking the window offline while the socket is open, so a second call
    // joins the one in flight. The retry after starting the services is part
    // of that load and must not wait for itself.
    if (afterStart) return loadOnce(true);
    if (!inflight) inflight = loadOnce(false).finally(() => (inflight = null));
    return inflight;
  },

  setView(view) {
    set({ view });
  },

  setOnline(online) {
    const was = get().online;
    set({ online });
    // Coming back from an outage: the configuration may have moved on while
    // we were away, so re-read rather than trust the mirror.
    if (online && !was) void get().load();
  },

  adoptSettings(settings) {
    set({ settings });
  },

  async saveSettings(patch) {
    const response = await api.saveSettings(patch);
    set({ settings: response.settings, online: true });
  },

  async refreshWidgets() {
    try {
      const widgets = await api.widgets();
      set({
        widgets: widgets.widgets,
        widgetVariants: widgets.variants ?? {},
        widgetOptions: widgets.options ?? {},
        widgetMeta: widgets.meta ?? {},
      });
    } catch {
      // Not fatal: the editor keeps the lists it has.
    }
  },

  async refreshUpdate() {
    try {
      set({ update: await api.update() });
      return true;
    } catch {
      return false;
    }
  },

  async saveQuickActions(config) {
    await api.saveQuickActions(config);
    // Read back: the backend fills in defaults and drops fields it does not
    // accept, and the editor should show what was actually stored.
    const stored = await api.quickActions();
    set({ quickActions: stored });
  },
}));

let inflight: Promise<void> | null = null;

async function loadOnce(afterStart: boolean): Promise<void> {
  try {
    // Quick actions are fetched separately because their endpoint returns
    // the unmasked tile list this window is allowed to edit, while
    // /api/settings deliberately scrubs commands and headers.
    const [health, settings, schemas, themes, widgets, quickActions] =
      await Promise.all([
        api.health(),
        api.settings(),
        api.moduleSchemas(),
        api.themes(),
        api.widgets(),
        api.quickActions().catch(() => null),
      ]);
    useStore.setState({
      ready: true,
      online: true,
      error: null,
      version: health.version,
      settings,
      schemas: schemas.modules,
      themes: themes.themes,
      themeMeta: themes.meta ?? {},
      widgets: widgets.widgets,
      widgetVariants: widgets.variants ?? {},
      widgetOptions: widgets.options ?? {},
      widgetMeta: widgets.meta ?? {},
      quickActions,
    });
    void useStore.getState().refreshUpdate();
    // The window may have started before the backend did, in which case the
    // first attempt at the dashboard's strings found nobody to ask.
    void loadDashboardStrings(i18n.language);
  } catch (err) {
    // Nothing answered. Inside the app that most likely means the services
    // are not running at all, which this window can fix rather than report:
    // it is usually opened from the tray, and the tray's Quit stops them.
    // Once only, so a backend that starts and then fails does not put us
    // into a loop.
    // Not during an update, which stops and starts the services itself.
    const updating = useStore.getState().update?.job?.phase === "running";
    if (!afterStart && !updating && inApp()) {
      useStore.setState({ starting: true, error: null });
      try {
        await startDashboard();
        if (await waitForBackend()) {
          useStore.setState({ starting: false });
          await useStore.getState().load(true);
          return;
        }
      } catch (startError) {
        console.warn("could not start the dashboard:", startError);
      }
      useStore.setState({ starting: false });
    }
    useStore.setState({
      online: false,
      error: err instanceof Error ? err.message : String(err),
    });
  }
}
