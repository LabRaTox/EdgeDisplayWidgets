import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, api } from "../api/client";
import { useDraft } from "../lib/useDraft";
import { useStore } from "../store";
import type { AutostartStatus, DisplaySettings, Gpu, GpuList, Units } from "../types";
import { DeviceModeCard } from "./DeviceModeCard";
import { SaveBar } from "./SaveBar";
import { UpdateCard } from "./UpdateView";

/**
 * Settings of this machine and its display.
 *
 * The autostart switch writes systemd user units and enables them, which is
 * why it saves immediately instead of going through the SaveBar: there is no
 * draft to keep: either the units are enabled or they are not, and the
 * answer comes back from `systemctl`, not from our own state.
 */
export function SystemView() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<AutostartStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .autostart()
      .then((value) => {
        if (!cancelled) setStatus(value);
      })
      .catch((exc: unknown) => {
        if (!cancelled) setError(exc instanceof Error ? exc.message : String(exc));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const toggle = async (enabled: boolean) => {
    setBusy(true);
    setError(null);
    try {
      setStatus(await api.setAutostart(enabled));
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  const disabled = busy || status === null || !status.supported;

  return (
    <div className="view">
      <div className="view-head">
        <h2>{t("system.title")}</h2>
        <p>{t("system.help")}</p>
      </div>

      <div className="card">
        <div className="row">
          <label htmlFor="autostart">{t("system.autostart")}</label>
          <div className="control">
            <input
              id="autostart"
              type="checkbox"
              checked={status?.enabled ?? false}
              disabled={disabled}
              onChange={(e) => void toggle(e.target.checked)}
            />
            <div className="hint">{t("system.autostart_help")}</div>
            {status && !status.supported && (
              <div className="hint warn">
                {status.session === false
                  ? t("system.no_session")
                  : [t("system.unsupported"), status.reason].filter(Boolean).join(" ")}
              </div>
            )}
            {error && <div className="hint warn">{error}</div>}
          </div>
        </div>

        {status && status.supported && (
          <div className="row">
            <label>{t("system.services")}</label>
            <div className="control">
              <div className="hint">
                {status.units.length > 0
                  ? status.units.join(", ")
                  : t("system.services_missing")}
              </div>
            </div>
          </div>
        )}
      </div>

      <UpdateCard />
      <DeviceModeCard />
      <DisplayCard />
    </div>
  );
}

/**
 * Burn-in protection for the panel: the pixel shift and the night window.
 *
 * Unlike autostart this is part of the config, so it is a draft with the
 * usual Save. The kiosk reads the block on its next reload, which the save
 * triggers.
 */
function DisplayCard() {
  const { t } = useTranslation();
  const settings = useStore((s) => s.settings);
  const saveSettings = useStore((s) => s.saveSettings);
  const { draft, dirty, state, edit, reset, save } = useDraft<DisplaySettings>(
    settings?.display ?? null,
  );
  const [gpus, setGpus] = useState<GpuList | null>(null);
  useEffect(() => {
    api.gpus().then(setGpus, () => setGpus(null));
  }, []);
  if (!draft) return null;

  const set = (patch: Partial<DisplaySettings>) => edit((d) => ({ ...d, ...patch }));
  const setNight = (patch: Partial<DisplaySettings["night"]>) =>
    edit((d) => ({ ...d, night: { ...d.night, ...patch } }));
  const number = (value: string, min: number, max: number, fallback: number) => {
    const n = Math.round(Number(value));
    return Number.isFinite(n) && value !== "" ? Math.max(min, Math.min(max, n)) : fallback;
  };

  return (
    <>
      <div className="card">
        <header>
          <h3>{t("system.display")}</h3>
        </header>
        <p className="hint">{t("system.display_help")}</p>

        <div className="row">
          <label htmlFor="units">{t("system.units")}</label>
          <div className="control">
            <select
              id="units"
              value={draft.units}
              onChange={(e) => set({ units: e.target.value as Units })}
            >
              <option value="metric">{t("system.units_metric")}</option>
              <option value="imperial">{t("system.units_imperial")}</option>
            </select>
            <div className="hint">{t("system.units_help")}</div>
          </div>
        </div>

        <div className="row">
          <label htmlFor="system-units">{t("system.system_units")}</label>
          <div className="control">
            <select
              id="system-units"
              value={draft.system_units ?? "same"}
              onChange={(e) =>
                set({ system_units: e.target.value as DisplaySettings["system_units"] })
              }
            >
              <option value="same">{t("system.system_units_same")}</option>
              <option value="metric">{t("system.units_metric")}</option>
              <option value="imperial">{t("system.units_imperial")}</option>
            </select>
            <div className="hint">{t("system.system_units_help")}</div>
          </div>
        </div>

        <div className="row">
          <label htmlFor="pixel-shift">{t("system.pixel_shift")}</label>
          <div className="control">
            <input
              id="pixel-shift"
              type="checkbox"
              checked={draft.pixel_shift}
              onChange={(e) => set({ pixel_shift: e.target.checked })}
            />
            <div className="hint">{t("system.pixel_shift_help")}</div>
          </div>
        </div>

        {draft.pixel_shift && (
          <div className="row">
            <label>{t("system.pixel_shift_how")}</label>
            <div className="control inline">
              <label className="inline">
                <span className="muted">{t("system.pixel_shift_range")}</span>
                <input
                  type="number"
                  min={1}
                  max={8}
                  style={{ width: 68 }}
                  value={draft.pixel_shift_range}
                  onChange={(e) =>
                    set({ pixel_shift_range: number(e.target.value, 1, 8, draft.pixel_shift_range) })
                  }
                />
                <span className="muted">px</span>
              </label>
              <label className="inline">
                <span className="muted">{t("system.pixel_shift_every")}</span>
                <input
                  type="number"
                  min={1}
                  max={120}
                  style={{ width: 68 }}
                  value={draft.pixel_shift_minutes}
                  onChange={(e) =>
                    set({
                      pixel_shift_minutes: number(e.target.value, 1, 120, draft.pixel_shift_minutes),
                    })
                  }
                />
                <span className="muted">{t("system.minutes")}</span>
              </label>
            </div>
          </div>
        )}

        {gpus && (gpus.units.length > 1 || draft.gpu !== "auto") && (
          <div className="row">
            <label htmlFor="gpu">{t("system.gpu")}</label>
            <div className="control">
              <select
                id="gpu"
                value={draft.gpu}
                onChange={(e) => set({ gpu: e.target.value as Gpu })}
              >
                <option value="auto">
                  {gpus.auto
                    ? t("system.gpu_auto_pick", { unit: t(`system.gpu_${gpus.auto}`) })
                    : t("system.gpu_auto")}
                </option>
                {(["nvidia", "amd", "intel"] as const)
                  .filter((unit) => gpus.units.includes(unit) || draft.gpu === unit)
                  .map((unit) => (
                    <option key={unit} value={unit}>
                      {t(`system.gpu_${unit}`)}
                    </option>
                  ))}
              </select>
              <div className="hint">{t("system.gpu_help")}</div>
              {settings && draft.gpu !== settings.display.gpu && (
                <div className="hint warn">{t("system.gpu_restart")}</div>
              )}
            </div>
          </div>
        )}

        <div className="row">
          <label htmlFor="night">{t("system.night")}</label>
          <div className="control">
            <input
              id="night"
              type="checkbox"
              checked={draft.night.enabled}
              onChange={(e) => setNight({ enabled: e.target.checked })}
            />
            <div className="hint">{t("system.night_help")}</div>
          </div>
        </div>

        {draft.night.enabled && (
          <>
            <div className="row">
              <label>{t("system.night_time")}</label>
              <div className="control inline">
                <input
                  type="time"
                  value={draft.night.start}
                  onChange={(e) => e.target.value && setNight({ start: e.target.value })}
                />
                <span className="muted">{t("system.night_until")}</span>
                <input
                  type="time"
                  value={draft.night.end}
                  onChange={(e) => e.target.value && setNight({ end: e.target.value })}
                />
              </div>
            </div>
            <div className="row">
              <label htmlFor="night-brightness">{t("system.night_brightness")}</label>
              <div className="control">
                <div className="inline">
                  <input
                    id="night-brightness"
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={draft.night.brightness}
                    onChange={(e) => setNight({ brightness: Number(e.target.value) })}
                  />
                  <span className="muted">
                    {draft.night.brightness === 0
                      ? t("system.night_off")
                      : `${draft.night.brightness} %`}
                  </span>
                </div>
                <div className="hint">{t("system.night_brightness_help")}</div>
              </div>
            </div>
            <div className="row">
              <label htmlFor="night-wake">{t("system.night_wake")}</label>
              <div className="control">
                <div className="inline">
                  <input
                    id="night-wake"
                    type="number"
                    min={1}
                    max={60}
                    style={{ width: 68 }}
                    value={draft.night.wake_minutes}
                    onChange={(e) =>
                      setNight({
                        wake_minutes: number(e.target.value, 1, 60, draft.night.wake_minutes),
                      })
                    }
                  />
                  <span className="muted">{t("system.minutes")}</span>
                </div>
                <div className="hint">{t("system.night_wake_help")}</div>
              </div>
            </div>
          </>
        )}
      </div>

      <SaveBar
        dirty={dirty}
        state={state}
        onReset={reset}
        onSave={() => void save((display: DisplaySettings) => saveSettings({ display }))}
      />
    </>
  );
}
