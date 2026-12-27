/**
 * Shapes the backend hands out. These mirror `_settings_view` in
 * backend/main.py and the module schema from `/api/modules/schema`.
 */

/** One editable field a module declares (backend/modules/base.py SettingField). */
export interface SettingField {
  key: string;
  type: "bool" | "int" | "float" | "text" | "select" | "list" | "color" | "strip_items";
  label_key: string;
  default: unknown;
  secret: boolean;
  min: number | null;
  max: number | null;
  step: number | null;
  options: string[] | null;
  placeholder_key: string | null;
  help_key: string | null;
  group_key: string | null;
  /** Display text per option, when the value itself is not readable. */
  option_labels: string[] | null;
  /** The same, but as i18n keys, for a list that is fixed in the schema. */
  option_label_keys: string[] | null;
  options_source: string | null;
  /** Shown only while these other fields have these values (one or a list). */
  depends_on: Record<string, unknown> | null;
}

/** Everything under `modules.<name>`: the common keys plus whatever the module adds. */
export interface ModuleSettings {
  enabled: boolean;
  interval: number | null;
  [key: string]: unknown;
}

export interface WidgetPlacement {
  id: string;
  col: number;
  row: number;
  colspan: number;
  rowspan: number;
  variant?: string | null;
  options?: Record<string, unknown>;
  /**
   * Stays put while the pages swipe, along the edge its space runs along in
   * full (see `findPin`). Left out rather than false when off.
   */
  pinned?: boolean;
  /** Legacy placement by named grid area; the backend resolves it to col/row. */
  area?: string | null;
}

export interface GridDef {
  columns: string;
  rows: string;
  areas: string[];
}

export interface Page {
  id: string;
  title: string;
  grid: GridDef;
  widgets: WidgetPlacement[];
}

export interface Settings {
  default_theme: string;
  /** The kiosk's language: "auto", "en" or "de" (see AppConfig.default_language). */
  default_language: string;
  /** Ask GitHub twice a day for a new version. */
  update_check?: boolean;
  display: DisplaySettings;
  appearance: AppearanceSettings;
  modules: Record<string, ModuleSettings>;
  pages: Page[];
}

/** Burn-in protection, see DisplayConfig in backend/config.py. */
export interface DisplaySettings {
  pixel_shift: boolean;
  pixel_shift_range: number;
  pixel_shift_minutes: number;
  night: {
    enabled: boolean;
    /** `HH:MM`, 24-hour clock. A start after the end runs over midnight. */
    start: string;
    end: string;
    /** Percent of normal brightness; 0 is black. */
    brightness: number;
    wake_minutes: number;
  };
  /** Graphics unit the kiosk renders on; `auto` moves off NVIDIA when it can. */
  gpu: Gpu;
  /** Temperatures on the display: `metric` in °C, `imperial` in °F. */
  units: Units;
  /** Processor, graphics card, memory and sensors; `same` follows `units`. */
  system_units: "same" | Units;
}

/** Over any theme, see AppearanceConfig in backend/config.py. */
export interface AppearanceSettings {
  /** Names in the wallpapers folder, one per page in turn. Empty: the theme's own. */
  wallpapers: string[];
  /** Percent; `null` keeps the theme's tile colour as it is. */
  tile_opacity: number | null;
}

export type Units = "metric" | "imperial";

export type Gpu = "auto" | "nvidia" | "amd" | "intel";

/** GET /api/system/gpus: the units in this PC and what `auto` takes. */
export interface GpuList {
  units: Exclude<Gpu, "auto">[];
  auto: Exclude<Gpu, "auto"> | null;
}

/**
 * A quick-action tile as `/api/quick_actions/config` returns it: the
 * unscrubbed shape, commands and headers included. `/api/settings` deliberately
 * strips those, which is why the editor uses the dedicated endpoint.
 *
 * The deck is a Stream-Deck-style grid: `x`/`y` place a tile on `page`, `w`/`h`
 * are its span in cells, and a tile with x/y unset flows into the next free
 * cell. A folder carries nested `tiles` and the position of its back button.
 */
export interface QuickAction {
  id: string;
  label?: string;
  kind: "shell" | "http" | "folder";
  icon?: string;
  color?: string | null;
  text_color?: string | null;
  confirm?: boolean;
  detach?: boolean;
  w?: number;
  h?: number;
  page?: number;
  x?: number | null;
  y?: number | null;
  /** This tile's label and icon size on the display, in pixels; empty is the default. */
  label_size?: number | null;
  icon_size?: number | null;
  back_x?: number;
  back_y?: number;
  command?: string[] | null;
  url?: string | null;
  method?: string;
  headers?: Record<string, string>;
  params?: Record<string, unknown>;
  /** YAML key `json`; the backend keeps the alias on the wire. */
  json?: unknown;
  tiles?: QuickAction[];
  status?: QuickActionStatus | null;
}

export interface QuickActionStatus {
  kind: "shell" | "http";
  command?: string[];
  url?: string;
  method?: string;
  headers?: Record<string, string>;
  params?: Record<string, string>;
  match?: string;
}

export interface QuickActionsConfig {
  actions: QuickAction[];
  columns: number;
  rows: number;
  timeout_seconds?: number;
  enabled?: boolean;
}

export interface ThemesResponse {
  themes: string[];
  default: string;
  /** Per theme: its name and where it comes from. */
  meta?: Record<string, ThemeMeta>;
}

export interface ThemeMeta {
  name: Localized;
  summary: Localized;
  builtin: boolean;
  version: string;
  author: string;
  license: string;
  source?: "store" | "local";
  description: Localized;
  changelog: Localized;
  support: string;
  screenshots: number;
  /** The same per language, for languages with pictures of their own. */
  screenshots_i18n?: Record<string, number>;
  icon_url: string;
}

export interface Health {
  ok: boolean;
  version: string;
  clients: number;
}

/** What `/api/widgets` returns: the available widgets and the variants they declare. */
export interface WidgetsResponse {
  widgets: string[];
  /** The ones among `widgets` that were installed from the store. */
  installed?: string[];
  /** What the widget page shows on each card. */
  meta?: Record<string, WidgetMeta>;
  /** Only widgets that declare variants appear here. */
  variants: Record<string, string[]>;
  /** Only widgets that declare options appear here. */
  options: Record<string, SettingField[]>;
}

/** What `/api/autostart` returns: whether the dashboard starts itself at login. */
export interface AutostartStatus {
  /** False when there is no systemd user session to switch anything in. */
  supported: boolean;
  enabled: boolean;
  /** Which units are installed in ~/.config/systemd/user. */
  units: string[];
  /** Why it cannot be switched, when `supported` is false. In English. */
  reason: string | null;
  /** False when the reason is a missing systemd user session. */
  session?: boolean;
}

/** One thing edgedash-device has to say, in English and German. */
export interface DeviceModeText {
  id: string;
  text: Record<string, string>;
}

/** Its answer to whether device mode can work on this computer. */
export interface DeviceModeCheck {
  possible: boolean;
  installed: boolean;
  /** Null when it is not installed, or from before the numbered releases. */
  installed_version: string | null;
  /** Why it is not possible. */
  reasons: DeviceModeText[];
  /** What is untried here, which stops nothing. */
  notes: DeviceModeText[];
  /** What an install adds to the system. */
  packages: { names: string[]; command: string[]; restart: boolean };
  connector: string | null;
}

/** An install or uninstall, under way or as it ended. */
export interface DeviceModeJob {
  action: "install" | "uninstall";
  running: boolean;
  /** Null until it has ended. */
  ok: boolean | null;
  id: string;
  text: Record<string, string> | null;
  waits_for_code: boolean;
  /** Counts how often the installer asked for the code. */
  attempt: number;
  /** What someone has typed on the Edge itself so far. */
  digits: string;
  notes: DeviceModeText[];
  reasons: DeviceModeText[];
  /** What went wrong outside the installer. */
  error: string | null;
  log: string[];
}

/** What `/api/device-mode` returns. */
export interface DeviceModeStatus {
  /** The edgedash-device release this version of Edge Dash installs. */
  release: string;
  /** Null until the release or an installed copy is there to ask. */
  check: DeviceModeCheck | null;
  /** Why the check gave no answer. Null when it did, or was not run. */
  check_error: string | null;
  /** The installed copy is older than the release. */
  update: boolean;
  job: DeviceModeJob | null;
}

/** New versions of Edge Dash, see backend/updates.py. */
export interface UpdateStatus {
  current: string;
  /** Where the installation came from. Only the first two can update themselves. */
  kind: "folder" | "arch" | "checkout" | "other";
  installable: boolean;
  available: {
    version: string;
    /** The release's notes, in Markdown. */
    notes: string;
    url: string;
    published_at: string | null;
  } | null;
  /** Unix time of the last answer from GitHub. */
  checked_at: number | null;
  /** The installation under way or the last one. */
  job: {
    phase: "running" | "done" | "failed";
    from: string;
    to: string;
    /** A code with a text under `update.error.<code>`, when it failed. */
    error: string;
    log: string;
    restart_needed: boolean;
  } | null;
}

/** A manifest text: one string, or one per language code. */
export type Localized = string | Record<string, string>;

/** One widget as a card on the widget page, built-in or installed. */
export interface WidgetMeta {
  name: Localized;
  summary: Localized;
  category: string;
  accent: string;
  /** A Tabler name (`ti:cpu`); built-in widgets have one. */
  symbol: string;
  /** An image in an installed widget's folder, relative to the backend. */
  icon_url: string;
  modules: string[];
  builtin: boolean;
  version: string;
  license: string;
  author?: string;
  source?: "store" | "local";
  warnings?: StoreWarning[];
  description: Localized;
  changelog: Localized;
  support: string;
  /** How many screenshots the manifest lists; fetched by position. */
  screenshots: number;
  /** The same per language, for languages with pictures of their own. */
  screenshots_i18n?: Record<string, number>;
  /** Only for installed widgets. */
  dependencies?: PluginDependencies;
  settings_page?: boolean;
  /** May be pinned: stay put along an edge while the pages swipe. */
  pinnable?: boolean;
  /** Offers a small view for the heartbeat strip (a manifest's `strip_item`). */
  strip_item?: boolean;
}

/** What a plugin needs besides its own files. */
export interface PluginDependencies {
  python?: string[];
  /** One name for all systems, or one per family (`arch`, `debian`, `fedora`). */
  system?: (string | Record<string, string>)[];
}

/** A finding of the store's review that the user should see before installing. */
export interface StoreWarning {
  kind: string;
  value: string;
  file: string;
  line: number | null;
}

export interface StoreVersion {
  version: string;
  sha256: string;
  size: number;
  min_app_version: string | null;
  dependencies?: PluginDependencies | null;
  downloads: number;
  released_at: string;
  icon_url: string | null;
  screenshot_urls: string[];
  /** Pictures of their own per language. Older stores do not have the field. */
  screenshot_urls_i18n?: Record<string, string[]>;
  changelog: string | null;
  changelog_i18n: Localized | null;
  warnings: StoreWarning[];
  /** Only in the detail answer: where this version stands. */
  state?: string;
  note?: string | null;
}

export interface StoreEntry {
  slug: string;
  /** What the plugin is: `widget` or `theme`. */
  kind: string;
  name: string;
  summary: string;
  category: string;
  author: string;
  license: string | null;
  source_url: string | null;
  rating: { up: number; down: number };
  /** When the plugin first appeared. Older stores do not say. */
  first_released_at?: string;
  latest: StoreVersion;
  i18n?: { name: Localized | null; summary: Localized | null; description?: Localized | null };
  /** Only in the detail answer. */
  description?: string | null;
  versions?: StoreVersion[];
  /** Added by the backend: what is installed here, if anything. */
  installed_version: string | null;
  update: boolean;
  compatible: boolean;
}

export interface StoreCatalog {
  count: number;
  plugins: StoreEntry[];
}

export interface InstalledPlugin {
  id: string;
  version: string;
  name: Localized;
  summary: Localized;
  modules: string[];
  author: string;
  warnings: StoreWarning[];
  installed_at: number | null;
}

/** One comment under a rating. */
export interface StoreComment {
  value: number;
  comment: string;
  author: string;
  at: string;
}

/** How a plugin is rated, and how you rated it. */
export interface StoreRating {
  up: number;
  down: number;
  mine: number | null;
  comment: string | null;
  comments: StoreComment[];
  /** True when the author asks: one cannot rate one's own plugin. */
  own?: boolean;
}

export interface StoreUser {
  id: number;
  handle: string;
  permissions: string[];
  banned: boolean;
}

/** What waits for review; only sent to accounts allowed to review. */
export interface StorePending {
  submissions: number;
  reports: number;
  url: string;
}

export interface DeviceStart {
  device_code: string;
  user_code: string;
  verification_uri: string;
  expires_in: number;
  interval: number;
}

/** What the store says about an archive it just took. */
export interface StoreUploadResult {
  slug: string;
  version: string;
  sha256: string;
  status: string;
  findings: number;
  warnings: number;
  message: string;
}

export interface StoreMine {
  count: number;
  plugins: {
    slug: string;
    name: string;
    visibility: string;
    removedAt: string | null;
    removedReason: string | null;
    versions: {
      version: string;
      status: string;
      stateNote: string | null;
      reviewNote: string | null;
      submittedAt: string;
      reviewedAt: string | null;
      downloadCount: number;
    }[];
  }[];
}

/** One answer of the weather location search, see backend/modules/weather.py. */
export interface WeatherPlace {
  /** How it reads on the tile: "Bloomington, IL". */
  label: string;
  name: string;
  admin1: string;
  admin2: string;
  country: string;
  country_code: string;
  lat: number;
  lon: number;
  timezone: string;
  population: number | null;
}

export type View =
  | "theme"
  | "widgets"
  | "actions"
  | "layout"
  | "system"
  | "about";
