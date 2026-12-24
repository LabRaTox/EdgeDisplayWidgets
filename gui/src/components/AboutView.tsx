import { useTranslation } from "react-i18next";

import { API_BASE, openExternal } from "../api/client";
import { useStore } from "../store";

/** Other things by the same author, worth a look if this one is useful. */
const SIBLINGS = [
  {
    name: "DECK//SWITCH",
    // Its own brand colour, not this window's accent: the two happen to match
    // today, and the name should keep looking right if ours ever changes.
    accent: "#3b82f6",
    logo: "/deckswitch.svg",
    descriptionKey: "about.deckswitch",
    url: "https://github.com/LabRaTox/Deck-Switch",
  },
  {
    name: "Nephthys",
    // A plain name without slashes, so the accent never shows; kept for the
    // shape of the list.
    accent: "#3b82f6",
    // The bot's avatar is a picture, not a mark, so it gets rounded corners.
    logo: "/nephthys.png",
    rounded: true,
    descriptionKey: "about.nephthys",
    url: "https://nephthys.app/",
  },
];

/**
 * A name of the NAME//NAME kind, with the slashes in the brand colour.
 *
 * The same construction as the EDGE//DASH wordmark in the top bar, which is
 * what makes the family recognisable.
 */
function Wordmark({ name, accent }: { name: string; accent: string }) {
  const parts = name.split("//");
  return (
    <>
      {parts.map((part, index) => (
        <span key={index}>
          {index > 0 && <span style={{ color: accent }}>//</span>}
          {part}
        </span>
      ))}
    </>
  );
}

const CREDITS: { name: string; what?: string; whatKey?: string; url: string }[] = [
  {
    name: "edgedash-device",
    whatKey: "about.device_mode",
    url: "https://github.com/rtylerdavis/edgedash-device",
  },
  { name: "Open-Meteo", what: "Wetterdaten / weather data", url: "https://open-meteo.com" },
  { name: "Tabler Icons", what: "MIT", url: "https://tabler.io/icons" },
  { name: "Qt Quick, PySide6", what: "Kiosk-Fenster / kiosk window", url: "https://www.qt.io" },
  { name: "Tauri", what: "Fensterrahmen / window frame", url: "https://tauri.app" },
];

export function AboutView() {
  const { t } = useTranslation();
  const version = useStore((s) => s.version);

  return (
    <div className="view">
      <div className="view-head">
        <h2>{t("about.title")}</h2>
        <p>{t("about.description")}</p>
      </div>

      <div className="card">
        <dl className="about-list">
          <dt>{t("about.version")}</dt>
          <dd>
            {__APP_VERSION__}
            {/* Backend and window ship together. They differ only while the
                backend still runs the old code after an update. */}
            {version && version !== __APP_VERSION__ && (
              <span className="hint warn"> {t("about.version_mismatch", { version })}</span>
            )}
          </dd>
          <dt>API</dt>
          <dd>{API_BASE}</dd>
        </dl>
      </div>

      <div className="card">
        <header>
          <h3>{t("about.siblings")}</h3>
        </header>
        <div className="card-body">
          {SIBLINGS.map((project) => (
            <button
              key={project.name}
              type="button"
              className="sibling"
              onClick={() => void openExternal(project.url)}
              title={project.url}
            >
              <img
                className={`sibling-logo ${"rounded" in project && project.rounded ? "rounded" : ""}`}
                src={project.logo}
                alt=""
              />
              <span className="sibling-text">
                <strong>
                  <Wordmark name={project.name} accent={project.accent} />
                </strong>
                <span className="hint">{t(project.descriptionKey)}</span>
                <span className="muted sibling-url">{project.url}</span>
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="card">
        <header>
          <h3>{t("about.credits")}</h3>
        </header>
        <div className="card-body">
          <dl className="about-list">
            {CREDITS.map((entry) => (
              <div key={entry.name} style={{ display: "contents" }}>
                <dt>{entry.name}</dt>
                <dd>
                  {entry.whatKey ? t(entry.whatKey) : entry.what} ·{" "}
                  <button
                    type="button"
                    className="linkish"
                    onClick={() => void openExternal(entry.url)}
                  >
                    {entry.url}
                  </button>
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  );
}
