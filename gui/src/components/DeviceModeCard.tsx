import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../api/client";
import { pick } from "../lib/localized";
import type { DeviceModeJob, DeviceModeStatus, DeviceModeText } from "../types";

/** While the installer runs. The code someone types on the Edge itself shows
 * up here too, so it should feel immediate. */
const POLL_MS = 400;

const message = (exc: unknown) => (exc instanceof Error ? exc.message : String(exc));

/**
 * Device mode: the Edge as a device of its own instead of a monitor.
 *
 * edgedash-device does the work and brings its own words, in both languages:
 * why it cannot run here, what is untried, each step and how it ended. This
 * card shows them as they come and only has words of its own for the rest.
 * Nothing is downloaded before someone presses a button.
 */
export function DeviceModeCard() {
  const { t, i18n } = useTranslation();
  const [status, setStatus] = useState<DeviceModeStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setStatus(await api.deviceMode());
      setError(null);
    } catch (exc) {
      setError(message(exc));
    }
  }, []);

  useEffect(() => void load(), [load]);

  // Asked again after every answer rather than on a fixed beat, so a slow
  // answer never has a second question on top of it. An error does not end
  // it: the installer goes on by itself.
  const running = status?.job?.running ?? false;
  useEffect(() => {
    if (!running) return;
    let timer = 0;
    let cancelled = false;
    const ask = async () => {
      await load();
      if (!cancelled) timer = window.setTimeout(() => void ask(), POLL_MS);
    };
    timer = window.setTimeout(() => void ask(), POLL_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [running, load]);

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      await load();
    } catch (exc) {
      setError(message(exc));
    } finally {
      setBusy(false);
    }
  };
  const change = (action: "install" | "uninstall") =>
    void act(() => api.changeDeviceMode(action, i18n.language.startsWith("de") ? "de" : "en"));

  const check = status?.check ?? null;
  const job = status?.job ?? null;
  const disabled = busy || running;

  return (
    <div className="card">
      <header>
        <h3>{t("device.title")}</h3>
      </header>
      <p className="hint">{t("device.help")}</p>

      <div className="row">
        <label>{t("device.state")}</label>
        <div className="control">
          {running ? (
            <div>{t("device.state_changing")}</div>
          ) : check ? (
            <div>
              {check.installed
                ? t("device.state_on", {
                    version: check.installed_version ?? t("device.version_unknown"),
                  })
                : check.possible
                  ? t("device.state_possible")
                  : t("device.state_impossible")}
            </div>
          ) : (
            status && (
              <div>{t(status.check_error ? "device.state_failed" : "device.state_unchecked")}</div>
            )
          )}
          {!running && status?.check_error && <div className="hint warn">{status.check_error}</div>}

          {!running && check && !check.installed && <Texts of={check.reasons} warn />}
          {!running && check && !check.installed && check.possible && (
            <>
              <Texts of={check.notes} />
              {check.packages.names.length > 0 && (
                <div className="hint">
                  {t(check.packages.restart ? "device.packages_restart" : "device.packages", {
                    names: check.packages.names.join(", "),
                  })}
                </div>
              )}
            </>
          )}

          <div className="inline wrap device-actions">
            {status && !running && !check?.installed && !check?.possible && (
              <button
                type="button"
                className="btn"
                disabled={disabled}
                onClick={() => void act(api.checkDeviceMode)}
              >
                {busy ? t("device.checking") : t(check || status.check_error ? "device.check_again" : "device.check")}
              </button>
            )}
            {check && !check.installed && check.possible && (
              <button
                type="button"
                className="btn primary"
                disabled={disabled}
                onClick={() => change("install")}
              >
                {t("device.install")}
              </button>
            )}
            {status?.update && !running && (
              <button
                type="button"
                className="btn primary"
                disabled={disabled}
                onClick={() => change("install")}
              >
                {t("device.update", { version: status.release })}
              </button>
            )}
            {check?.installed && (
              <button
                type="button"
                className="btn danger"
                disabled={disabled}
                onClick={() => change("uninstall")}
              >
                {t("device.uninstall")}
              </button>
            )}
          </div>
          {status && !check && !status.check_error && !running && (
            <div className="hint">{t("device.check_help", { version: status.release })}</div>
          )}
          {error && <div className="hint warn">{error}</div>}
        </div>
      </div>

      {job && <Progress job={job} onAnswer={(code) => void act(() => api.answerDeviceMode(code))} />}
    </div>
  );
}

function Texts({ of, warn = false }: { of: DeviceModeText[]; warn?: boolean }) {
  return of.map((item) => (
    <div key={item.id} className={warn ? "hint warn" : "hint"}>
      {pick(item.text)}
    </div>
  ));
}

/** What the installer is doing, the field for the code, and how it ended. */
function Progress({ job, onAnswer }: { job: DeviceModeJob; onAnswer: (code: string) => void }) {
  const { t } = useTranslation();
  const [code, setCode] = useState("");
  // The code can also be typed on the Edge itself; its digits come along.
  const shown = job.digits || code;

  // Each time the installer asks, from an empty field.
  useEffect(() => setCode(""), [job.attempt]);

  return (
    <div className="row">
      <label htmlFor="device-code">
        {t(job.action === "install" ? "device.setting_up" : "device.removing")}
      </label>
      <div className="control">
        {job.text && <div className={job.ok ? "device-text ok" : "device-text"}>{pick(job.text)}</div>}
        {job.id === "starting" && <div className="device-text">{t("device.starting")}</div>}
        {job.error && <div className="hint warn">{job.error}</div>}
        <Texts of={job.reasons} warn />
        <Texts of={job.notes} />

        {job.waits_for_code && (
          <form
            className="inline wrap device-actions"
            onSubmit={(event) => {
              event.preventDefault();
              if (shown) onAnswer(shown);
            }}
          >
            <input
              id="device-code"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              autoFocus
              maxLength={6}
              style={{ width: 96 }}
              aria-label={t("device.code")}
              placeholder={t("device.code")}
              value={shown}
              onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
            />
            <button type="submit" className="btn primary" disabled={!shown}>
              {t("device.confirm")}
            </button>
            <button type="button" className="btn" onClick={() => onAnswer("")}>
              {t("common.cancel")}
            </button>
          </form>
        )}

        {job.ok === false && job.log.length > 0 && (
          <details className="device-log">
            <summary>{t("device.log")}</summary>
            <pre>{job.log.join("\n")}</pre>
          </details>
        )}
      </div>
    </div>
  );
}
