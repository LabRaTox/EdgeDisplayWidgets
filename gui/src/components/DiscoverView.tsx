import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { api, images } from "../api/client";
import { discoverRows, firstRelease, popularRow, type PopularEntry } from "../lib/discover";
import { storeScreenshotCount } from "../lib/images";
import { pick } from "../lib/localized";
import type { StoreEntry } from "../types";
import { Icon } from "./Icon";
import { Warnings } from "./PluginDetail";

/** The start page of the store: what is new, what was updated, what people like. */
export function DiscoverView({
  catalog,
  installed,
  updates,
  categories,
  busy,
  onCategory,
  onInstall,
  onOpen,
}: {
  catalog: StoreEntry[] | null;
  installed: ReadonlySet<string>;
  updates: ReadonlySet<string>;
  /** The categories that hold something. */
  categories: readonly string[];
  /** The id being installed right now, or empty. */
  busy: string;
  onCategory: (category: string) => void;
  onInstall: (plugin: StoreEntry) => void;
  onOpen: (slug: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const [popular, setPopular] = useState<{ days: number; plugins: PopularEntry[] } | null>(null);

  // Without this answer only the one row is missing.
  useEffect(() => {
    api
      .storePopular()
      .then(setPopular)
      .catch(() => setPopular(null));
  }, []);

  if (!catalog) return <p className="hint">{t("discover.loading")}</p>;
  if (catalog.length === 0) return <p className="empty-note">{t("discover.empty")}</p>;

  const rows = discoverRows(catalog);
  const liked = popularRow(catalog, popular?.plugins ?? []);
  const downloads = new Map(liked.map(({ plugin, recent }) => [plugin.slug, recent]));
  const tiles = (plugins: StoreEntry[], when: (plugin: StoreEntry) => string) =>
    plugins.map((plugin) => (
      <DiscoverTile
        key={plugin.slug}
        plugin={plugin}
        when={when(plugin)}
        installed={installed.has(plugin.slug)}
        update={updates.has(plugin.slug)}
        onOpen={() => onOpen(plugin.slug)}
      />
    ));
  const day = (time: number) => new Date(time).toLocaleDateString(i18n.language);
  const first = (plugin: StoreEntry) => day(firstRelease(plugin));
  const latest = (plugin: StoreEntry) =>
    `${plugin.latest.version} · ${day(Date.parse(plugin.latest.released_at))}`;

  return (
    <div className="discover">
      {categories.length > 0 && (
        <nav className="discover-categories" aria-label={t("discover.categories")}>
          {categories.map((category) => (
            <button key={category} type="button" onClick={() => onCategory(category)}>
              {t(`widgets.category.${category}`)}
            </button>
          ))}
        </nav>
      )}
      {rows.hero && (
        <DiscoverBanner
          key={rows.hero.slug}
          plugin={rows.hero}
          installed={installed.has(rows.hero.slug)}
          busy={busy === rows.hero.slug}
          onInstall={onInstall}
          onOpen={onOpen}
        />
      )}
      {rows.fresh.length > 0 && (
        <DiscoverRow title={t("discover.fresh")}>{tiles(rows.fresh, first)}</DiscoverRow>
      )}
      {popular && liked.length > 0 && (
        <DiscoverRow title={t("discover.popular")}>
          {tiles(
            liked.map(({ plugin }) => plugin),
            (plugin) =>
              t("discover.downloads", { count: downloads.get(plugin.slug), days: popular.days }),
          )}
        </DiscoverRow>
      )}
      {rows.updated.length > 0 && (
        <DiscoverRow title={t("discover.updated")}>{tiles(rows.updated, latest)}</DiscoverRow>
      )}
      {rows.rated.length > 0 && (
        <DiscoverRow title={t("discover.rated")}>{tiles(rows.rated, latest)}</DiscoverRow>
      )}
    </div>
  );
}

/** The newest plugin in large, with the short way to installing it. */
function DiscoverBanner({
  plugin,
  installed,
  busy,
  onInstall,
  onOpen,
}: {
  plugin: StoreEntry;
  installed: boolean;
  busy: boolean;
  onInstall: (plugin: StoreEntry) => void;
  onOpen: (slug: string) => void;
}) {
  const { t, i18n } = useTranslation();
  const [confirming, setConfirming] = useState(false);
  const name = pick(plugin.i18n?.name, plugin.name);
  const category = `widgets.category.${plugin.category}`;

  return (
    <section className="discover-banner" aria-label={name}>
      <DiscoverCover plugin={plugin} name={name} />
      <div className="discover-banner-text">
        <span className="discover-banner-label">{t("discover.newest")}</span>
        <div className="discover-banner-title">
          <DiscoverIcon plugin={plugin} name={name} />
          <div>
            <h3>{name}</h3>
            <span>
              {t("widgets.by_author", { author: plugin.author })}
              {i18n.exists(category) && ` · ${t(category)}`}
            </span>
          </div>
        </div>
        <p>{pick(plugin.i18n?.summary, plugin.summary)}</p>
        {confirming && <Warnings warnings={plugin.latest.warnings} />}
        {!plugin.compatible && (
          <p className="error-text">
            {t("widgets.needs_version", { version: plugin.latest.min_app_version })}
          </p>
        )}
        <div className="inline">
          {installed ? (
            <span className="tag-store">{t("discover.installed")}</span>
          ) : (
            <button
              type="button"
              className={confirming ? "btn danger" : "btn primary"}
              disabled={busy || !plugin.compatible}
              onClick={() => {
                // As on the card in the list: with findings, the first click
                // only shows them.
                if (plugin.latest.warnings.length > 0 && !confirming) {
                  setConfirming(true);
                  return;
                }
                setConfirming(false);
                onInstall(plugin);
              }}
            >
              {busy
                ? t("widgets.installing")
                : confirming
                  ? t("widgets.install_anyway")
                  : t("widgets.install")}
            </button>
          )}
          <button type="button" className="btn" onClick={() => onOpen(plugin.slug)}>
            {t("discover.details")}
          </button>
        </div>
      </div>
    </section>
  );
}

/** One row to page through sideways. An arrow shows only where there is more. */
function DiscoverRow({ title, children }: { title: string; children: ReactNode }) {
  const { t } = useTranslation();
  const track = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState({ left: false, right: false });

  useEffect(() => {
    const el = track.current;
    if (!el) return;
    const measure = () => {
      const left = el.scrollLeft > 1;
      const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
      setMore((old) => (old.left === left && old.right === right ? old : { left, right }));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    el.addEventListener("scroll", measure, { passive: true });
    return () => {
      observer.disconnect();
      el.removeEventListener("scroll", measure);
    };
  }, [children]);

  const page = (direction: 1 | -1) => {
    const el = track.current;
    if (!el) return;
    // By whole tiles, so none is cut off on the left.
    const [first, second] = [...el.children] as HTMLElement[];
    const step = first && second ? second.offsetLeft - first.offsetLeft : el.clientWidth;
    const count = Math.max(1, Math.floor(el.clientWidth / step));
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ left: direction * count * step, behavior: calm ? "auto" : "smooth" });
  };

  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      <div className="discover-row">
        <div className={more.right ? "discover-track fade" : "discover-track"} ref={track}>
          {children}
        </div>
        {more.left && (
          <button
            type="button"
            className="discover-arrow left"
            aria-label={t("discover.back")}
            onClick={() => page(-1)}
          >
            <Icon icon="ti:arrow-left" />
          </button>
        )}
        {more.right && (
          <button
            type="button"
            className="discover-arrow right"
            aria-label={t("discover.forward")}
            onClick={() => page(1)}
          >
            <Icon icon="ti:arrow-right" />
          </button>
        )}
      </div>
    </section>
  );
}

function DiscoverTile({
  plugin,
  when,
  installed,
  update,
  onOpen,
}: {
  plugin: StoreEntry;
  when: string;
  installed: boolean;
  update: boolean;
  onOpen: () => void;
}) {
  const { t, i18n } = useTranslation();
  const name = pick(plugin.i18n?.name, plugin.name);
  const category = `widgets.category.${plugin.category}`;

  return (
    <button type="button" className="discover-tile" onClick={onOpen}>
      <DiscoverCover plugin={plugin} name={name} />
      <span className="discover-info">
        <DiscoverIcon plugin={plugin} name={name} />
        <span className="discover-text">
          <strong>{name}</strong>
          <span>
            {t("widgets.by_author", { author: plugin.author })}
            {i18n.exists(category) && ` · ${t(category)}`}
          </span>
          <span>{pick(plugin.i18n?.summary, plugin.summary)}</span>
          <span className="discover-meta">
            {when}
            {plugin.rating.up > 0 && ` · ♥ ${plugin.rating.up}`}
            {(installed || update) && (
              <span className="tag-store">
                {t(update ? "discover.update" : "discover.installed")}
              </span>
            )}
          </span>
        </span>
      </span>
    </button>
  );
}

/**
 * The large picture: the first screenshot.
 *
 * Their shapes run from a flat strip to upright. The whole picture is shown,
 * with a blurred copy behind it to fill the rest. An upright one would end up
 * as a thin line that way, so it shows its upper part instead.
 */
function DiscoverCover({ plugin, name }: { plugin: StoreEntry; name: string }) {
  const { i18n } = useTranslation();
  const [failed, setFailed] = useState(false);
  const [tall, setTall] = useState(false);

  if (storeScreenshotCount(i18n.language, plugin.latest) === 0 || failed) {
    return (
      <span className="discover-cover">
        <DiscoverIcon plugin={plugin} name={name} />
      </span>
    );
  }
  const src = images.storeScreenshot(plugin.slug, plugin.latest.version, 0, i18n.language);
  return (
    <span className="discover-cover">
      <img className="backdrop" src={src} alt="" loading="lazy" />
      <img
        className={tall ? "shot tall" : "shot"}
        src={src}
        alt=""
        loading="lazy"
        onLoad={({ currentTarget: img }) => setTall(img.naturalHeight > img.naturalWidth * 0.8)}
        onError={() => setFailed(true)}
      />
    </span>
  );
}

function DiscoverIcon({ plugin, name }: { plugin: StoreEntry; name: string }) {
  const [failed, setFailed] = useState(false);
  if (!plugin.latest.icon_url || failed) {
    return (
      <span className="discover-icon placeholder" aria-hidden="true">
        {name.slice(0, 1).toUpperCase()}
      </span>
    );
  }
  return (
    <img
      className="discover-icon"
      src={images.storeIcon(plugin.slug, plugin.latest.version)}
      alt=""
      loading="lazy"
      onError={() => setFailed(true)}
    />
  );
}
