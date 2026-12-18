import { useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { API_BASE, api } from "../api/client";
import { useDraft } from "../lib/useDraft";
import { useStore } from "../store";
import { pick } from "../lib/localized";
import type { Localized, Settings } from "../types";
import { SaveBar } from "./SaveBar";

/** Language choices for the *kiosk*; the window's own language is in the menu. */
const DISPLAY_LANGUAGES = ["auto", "en", "de"];

/** What "own opacity" starts at: readable over a busy picture. */
const DEFAULT_OPACITY = 80;

interface ThemeDraft {
  default_theme: string;
  default_language: string;
  appearance: { tile_opacity: number | null };
}

export function ThemeView() {
  const { t } = useTranslation();
  const settings = useStore((s) => s.settings);
  const themes = useStore((s) => s.themes);
  const themeMeta = useStore((s) => s.themeMeta);
  const saveSettings = useStore((s) => s.saveSettings);

  // Memoised because it is built here rather than taken from the store: an
  // object rebuilt on every render makes every render look like a change to
  // whatever consumes it. useDraft compares by value and would cope, but not
  // handing it churn in the first place is cheaper and clearer.
  const upstream: ThemeDraft | null = useMemo(
    () =>
      settings
        ? {
            default_theme: settings.default_theme,
            default_language: settings.default_language ?? "auto",
            appearance: { tile_opacity: settings.appearance?.tile_opacity ?? null },
          }
        : null,
    [settings],
  );
  const { draft, dirty, state, edit, reset, save } = useDraft(upstream);
  if (!draft) return null;

  return (
    <div className="view">
      <div className="view-head">
        <h2>{t("theme.title")}</h2>
        <p>{t("theme.help")}</p>
      </div>

      <div className="card">
        <div className="theme-grid">
          {themes.map((name) => (
            <button
              key={name}
              type="button"
              className={`theme-tile ${draft.default_theme === name ? "active" : ""}`}
              onClick={() => edit((d) => ({ ...d, default_theme: name }))}
            >
              <ThemeSwatch name={name} />
              {themeLabel(name, themeMeta[name]?.name)}
            </button>
          ))}
        </div>
      </div>

      <WallpaperCard />

      <div className="card">
        <div className="row">
          <label htmlFor="tile-opacity-theme">{t("theme.opacity")}</label>
          <div className="control">
            <label className="inline">
              <input
                id="tile-opacity-theme"
                type="checkbox"
                checked={draft.appearance.tile_opacity === null}
                onChange={(e) =>
                  edit((d) => ({
                    ...d,
                    appearance: { tile_opacity: e.target.checked ? null : DEFAULT_OPACITY },
                  }))
                }
              />
              <span>{t("theme.opacity_from_theme")}</span>
            </label>
            {draft.appearance.tile_opacity !== null && (
              <label className="inline">
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  aria-label={t("theme.opacity")}
                  value={draft.appearance.tile_opacity}
                  onChange={(e) =>
                    edit((d) => ({ ...d, appearance: { tile_opacity: Number(e.target.value) } }))
                  }
                />
                <span className="muted">{draft.appearance.tile_opacity} %</span>
              </label>
            )}
            <div className="hint">{t("theme.opacity_help")}</div>
          </div>
        </div>

        <div className="row">
          <label htmlFor="display-language">{t("theme.language")}</label>
          <div className="control">
            <select
              id="display-language"
              value={draft.default_language}
              onChange={(e) => edit((d) => ({ ...d, default_language: e.target.value }))}
            >
              {DISPLAY_LANGUAGES.map((code) => (
                <option key={code} value={code}>
                  {code === "auto" ? t("theme.language_auto") : code.toUpperCase()}
                </option>
              ))}
            </select>
            <div className="hint">{t("theme.language_help")}</div>
          </div>
        </div>
      </div>

      <SaveBar
        dirty={dirty}
        state={state}
        onReset={reset}
        onSave={() =>
          void save(async (value: ThemeDraft) => {
            await saveSettings(value as unknown as Partial<Settings>);
          })
        }
      />
    </div>
  );
}

/**
 * The user's own pictures behind the pages. Adding or removing one takes
 * effect at once, like installing a plugin, so it stays out of the draft:
 * the backend keeps the file and its place in the config together.
 */
function WallpaperCard() {
  const { t } = useTranslation();
  const settings = useStore((s) => s.settings);
  const names = settings?.appearance?.wallpapers ?? [];
  const adoptSettings = useStore((s) => s.adoptSettings);
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async (work: () => Promise<{ settings: Settings }>) => {
    setBusy(true);
    setError("");
    try {
      adoptSettings((await work()).settings);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const add = async (files: File[]) => {
    // One after the other: each upload adds to the list the previous one left.
    for (const file of files) {
      await run(() => api.addWallpaper(file));
    }
  };

  return (
    <div className="card">
      <header>
        <h3>{t("theme.wallpapers")}</h3>
      </header>
      <p className="hint">{t("theme.wallpapers_help")}</p>
      {names.length > 0 && (
        <div className="wallpaper-grid">
          {names.map((name, index) => (
            <div key={name} className="wallpaper-tile">
              <img src={api.wallpaperUrl(name)} alt={t("theme.wallpaper_n", { n: index + 1 })} />
              <button
                type="button"
                className="btn small danger"
                disabled={busy}
                onClick={() => void run(() => api.removeWallpaper(name))}
              >
                {t("theme.wallpaper_remove")}
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="inline">
        <input
          ref={fileInput}
          type="file"
          accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
          multiple
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = "";
            if (files.length) void add(files);
          }}
        />
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => fileInput.current?.click()}
        >
          {t("theme.wallpaper_add")}
        </button>
      </div>
      {error && <p className="error-text">{error}</p>}
    </div>
  );
}

/**
 * A strip of the theme's own CSS, rendered by letting the browser load the
 * actual stylesheet into an isolated frame. Guessing at colours would drift
 * from the themes the moment someone edits one; this cannot.
 */
/**
 * What a theme is called. Built-in ones go by their file name, installed ones
 * by the name in their manifest, in the window's language where it has one.
 */
export function themeLabel(id: string, name: Localized | undefined): string {
  return pick(name, id);
}

export function ThemeSwatch({ name, className = "theme-swatch" }: { name: string; className?: string }) {
  const href = `${API_BASE}/css/themes/${encodeURIComponent(name)}.css`;
  const html = `<!doctype html><link rel="stylesheet" href="${href}">
    <style>
      html,body{margin:0;height:100%}
      body{background:var(--bg,#111);display:flex;align-items:stretch}
      i{flex:1}
      .a{background:var(--accent,#3b82f6)}
      .b{background:var(--accent-2,var(--accent,#666))}
      .c{background:var(--panel,var(--bg-raised,#222))}
    </style>
    <i class="c"></i><i class="a"></i><i class="b"></i><i class="c"></i>`;
  return (
    <iframe
      className={className}
      title={name}
      srcDoc={html}
      tabIndex={-1}
      scrolling="no"
    />
  );
}
