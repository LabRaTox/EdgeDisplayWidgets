import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, api } from "../api/client";
import type { ModuleSettings, WeatherPlace } from "../types";

/** Wait this long after the last key before searching. */
const SEARCH_DELAY_MS = 400;

/**
 * Where the weather is for: a search instead of coordinates.
 *
 * The weather module fetches by latitude and longitude; the name is only
 * what the tile shows. Typing a town into the name alone therefore changed
 * the label and kept the weather of wherever the coordinates pointed. Here
 * a place is searched for (a postal code, a name, "City, ST") and choosing
 * one sets the name and both coordinates together. The name can still be
 * reworded afterwards, and coordinates can still be typed for a spot no
 * search finds.
 */
export function WeatherPlaceField({
  value,
  onChange,
}: {
  value: ModuleSettings;
  onChange: (next: ModuleSettings) => void;
}) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<WeatherPlace[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  // Only the answer to the latest search is shown; slower earlier ones are dropped.
  const latest = useRef(0);

  const search = async (text: string) => {
    const trimmed = text.trim();
    const mine = ++latest.current;
    if (trimmed.length < 3) {
      setResults(null);
      setBusy(false);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const answer = await api.weatherPlaces(trimmed, i18n.language.slice(0, 2));
      if (mine === latest.current) setResults(answer.results);
    } catch (exc) {
      if (mine !== latest.current) return;
      setResults(null);
      setError(exc instanceof ApiError || exc instanceof Error ? exc.message : String(exc));
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => void search(query), SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
    // `search` is recreated each render; the query is what matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  const choose = (place: WeatherPlace) => {
    // `auto` lets Open-Meteo use the place's own time zone, which is what a
    // new place wants even if the old one had a fixed zone.
    onChange({ ...value, name: place.label, lat: place.lat, lon: place.lon, timezone: "auto" });
    setPicked(place.label);
    setResults(null);
    setQuery("");
  };

  const lat = Number(value.lat);
  const lon = Number(value.lon);
  const hasCoords = Number.isFinite(lat) && Number.isFinite(lon) && value.lat !== undefined;

  return (
    <>
      <div className="row">
        <label htmlFor="weather-search">{t("weather.place")}</label>
        <div className="control weather-place">
          <div className="weather-now">
            <strong>{String(value.name ?? "") || t("weather.not_set")}</strong>
            {hasCoords && (
              <span className="muted">
                {lat.toFixed(4)}, {lon.toFixed(4)}
              </span>
            )}
          </div>
          <input
            id="weather-search"
            type="search"
            autoComplete="off"
            placeholder={t("weather.search_placeholder")}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPicked(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                // Enter on a single answer takes it; otherwise it searches now.
                if (results && results.length === 1) choose(results[0]);
                else void search(query);
              }
            }}
          />
          {busy && <div className="hint">{t("weather.searching")}</div>}
          {error && <div className="error-text">{t("weather.search_failed", { reason: error })}</div>}
          {!busy && results && results.length === 0 && (
            <div className="hint warn">{t("weather.no_results")}</div>
          )}
          {results && results.length > 0 && (
            <div className="place-results" role="listbox">
              {results.map((place) => (
                <button
                  key={`${place.lat},${place.lon}`}
                  type="button"
                  role="option"
                  aria-selected={false}
                  className="place-result"
                  onClick={() => choose(place)}
                >
                  <strong>{place.label}</strong>
                  <span className="muted">
                    {[place.admin2, place.country].filter(Boolean).join(", ")}
                  </span>
                </button>
              ))}
            </div>
          )}
          {picked && <div className="hint ok">{t("weather.picked", { name: picked })}</div>}
          <div className="hint">{t("weather.place_help")}</div>
        </div>
      </div>

      <div className="row">
        <label htmlFor="weather-name">{t("weather.shown_as")}</label>
        <div className="control">
          <input
            id="weather-name"
            value={String(value.name ?? "")}
            onChange={(e) => onChange({ ...value, name: e.target.value })}
          />
          <details className="weather-manual">
            <summary>{t("weather.manual")}</summary>
            <div className="grid-2">
              <label className="inline">
                <span className="muted">lat</span>
                <input
                  type="number"
                  step="0.0001"
                  value={value.lat === undefined ? "" : String(value.lat)}
                  onChange={(e) => onChange({ ...value, lat: Number(e.target.value) })}
                />
              </label>
              <label className="inline">
                <span className="muted">lon</span>
                <input
                  type="number"
                  step="0.0001"
                  value={value.lon === undefined ? "" : String(value.lon)}
                  onChange={(e) => onChange({ ...value, lon: Number(e.target.value) })}
                />
              </label>
            </div>
          </details>
        </div>
      </div>
    </>
  );
}
