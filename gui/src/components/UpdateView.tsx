import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, api, openExternal, restartWindow } from "../api/client";
import { blocks, imageUrl, isOlder, spans } from "../lib/releaseNotes";
import { useStore } from "../store";
import type { UpdateStatus } from "../types";
import { Modal } from "./Modal";

/** The version this window has already started itself again for. */
const RESTARTED_KEY = "edge-dashboard-gui.update-restarted";

const POLL_MS = 2000;
/** After this long without an answer the update counts as gone wrong. */
const SILENCE_MS = 3 * 60 * 1000;

const openDialog = () => useStore.setState({ updateDialog: true });

/** A code from the backend in words. Anything else is shown as it came. */
function useErrorText() {
  const { t, i18n } = useTranslation();
  return (cause: unknown): string => {
    const code = cause instanceof ApiError || cause instanceof Error ? cause.message : String(cause);
    const key = `update.error.${code}`;
    return i18n.exists(key) ? t(key) : code;
  };
}

function Line({ text }: { text: string }) {
  return (
    <>
      {spans(text).map((span, i) =>
        span.kind === "strong" ? (
          <strong key={i}>{span.text}</strong>
        ) : span.kind === "em" ? (
          <em key={i}>{span.text}</em>
        ) : span.kind === "code" ? (
          <code key={i}>{span.text}</code>
        ) : (
          span.text
        ),
      )}
    </>
  );
}

/** A picture of the notes; a click shows it in full size in the browser. */
function Picture({ src, alt }: { src: string | null; alt: string }) {
  const [failed, setFailed] = useState(false);
  // Without a connection the description says what would be there.
  if (!src || failed) return alt ? <p className="hint">{alt}</p> : null;
  return (
    <button type="button" className="update-picture" onClick={() => void openExternal(src)}>
      <img src={src} alt={alt} onError={() => setFailed(true)} />
    </button>
  );
}

function ReleaseNotes({ notes, version }: { notes: string; version: string }) {
  return (
    <div className="update-notes">
      {blocks(notes).map((block, i) =>
        block.kind === "heading" ? (
          <h4 key={i}>
            <Line text={block.text} />
          </h4>
        ) : block.kind === "image" ? (
          <Picture key={i} src={imageUrl(block.src, version)} alt={block.alt} />
        ) : block.kind === "paragraph" ? (
          <p key={i}>
            <Line text={block.text} />
          </p>
        ) : (
          <ul key={i}>
            {block.items.map((item, j) => (
              <li key={j}>
                <Line text={item} />
              </li>
            ))}
          </ul>
        ),
      )}
    </div>
  );
}

/** The button in the top bar, there only while a new version is on offer. */
export function UpdateButton() {
  const { t } = useTranslation();
  const update = useStore((s) => s.update);
  if (!update?.available || update.job?.phase === "running") return null;
  return (
    <button
      type="button"
      className="btn small primary"
      title={t("update.available", { version: update.available.version })}
      onClick={openDialog}
    >
      {t("update.button")}
    </button>
  );
}

/** What is new, and the button that installs it. */
export function UpdateDialog() {
  const open = useStore((s) => s.updateDialog);
  const update = useStore((s) => s.update);
  if (!open || !update?.available) return null;
  return <UpdateDialogContent update={update} offered={update.available} />;
}

function UpdateDialogContent({
  update,
  offered,
}: {
  update: UpdateStatus;
  offered: NonNullable<UpdateStatus["available"]>;
}) {
  const { t } = useTranslation();
  const errorText = useErrorText();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const close = useCallback(() => {
    // While the installation gets going the dialog stays: if that fails, the
    // reason would be shown nowhere else.
    if (!busy) useStore.setState({ updateDialog: false });
  }, [busy]);

  const install = async () => {
    setBusy(true);
    setError("");
    try {
      // From here on the banner reports.
      const next = await api.installUpdate(offered.version);
      useStore.setState({ update: next, updateDialog: false });
    } catch (cause) {
      setError(errorText(cause));
      setBusy(false);
    }
  };

  return (
    <Modal
      title={t("update.available", { version: offered.version })}
      onClose={close}
      width={720}
      footer={
        <>
          {error && <span className="error-text update-error">{error}</span>}
          <button type="button" className="btn" disabled={busy} onClick={close}>
            {t("update.later")}
          </button>
          {update.installable ? (
            <button type="button" className="btn primary" disabled={busy} onClick={() => void install()}>
              {busy ? t("update.preparing") : t("update.install")}
            </button>
          ) : (
            <button type="button" className="btn primary" onClick={() => void openExternal(offered.url)}>
              {t("update.on_github")}
            </button>
          )}
        </>
      }
    >
      <p className="hint">
        {t("update.installed", { version: update.current })}{" "}
        {t(
          update.installable
            ? "update.install_hint"
            : update.kind === "checkout"
              ? "update.checkout"
              : "update.other",
        )}
      </p>
      {offered.notes && <ReleaseNotes notes={offered.notes} version={offered.version} />}
    </Modal>
  );
}

/** Goes along with an installation and says how it ended. */
export function UpdateBanner() {
  const { t } = useTranslation();
  const errorText = useErrorText();
  const update = useStore((s) => s.update);
  const version = useStore((s) => s.version);
  const refresh = useStore((s) => s.refreshUpdate);
  const [restartError, setRestartError] = useState("");

  const job = update?.job ?? null;
  const running = job?.phase === "running";
  useEffect(() => {
    if (!running) return;
    let answered = Date.now();
    const timer = window.setInterval(() => {
      void refresh().then((ok) => {
        if (ok) {
          answered = Date.now();
        } else if (Date.now() - answered > SILENCE_MS) {
          // The backend does not come back. Forgetting the update brings the
          // offline banner, which can start it.
          useStore.setState({ update: null });
        }
      });
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  // The window carries its pages in its own program file. After an update the
  // old ones still run, so it starts itself again once the installation is
  // through. In a checkout nobody has replaced the file.
  const outdated =
    update !== null &&
    update.kind !== "checkout" &&
    !running &&
    job?.phase !== "failed" &&
    !job?.restart_needed &&
    version !== "" &&
    isOlder(__APP_VERSION__, version);
  useEffect(() => {
    // Once per version: if the file was not replaced, the window would be
    // just as old afterwards and start itself again without end.
    if (!outdated || localStorage.getItem(RESTARTED_KEY) === version) return;
    localStorage.setItem(RESTARTED_KEY, version);
    restartWindow().catch((cause: unknown) => setRestartError(String(cause)));
  }, [outdated, version]);

  if (!update) return null;

  const dismiss = () => {
    api.dismissUpdate().then(
      (next) => useStore.setState({ update: next }),
      () => undefined,
    );
  };

  if (running) {
    return (
      <div className="update-bar" role="status">
        <div className="update-text">
          <strong>{t("update.running", { version: job.to })}</strong>
          <span className="hint">{t("update.running_hint")}</span>
        </div>
      </div>
    );
  }

  if (job?.phase === "failed") {
    return (
      <div className="update-bar failed" role="alert">
        <div className="update-text">
          <strong>{t("update.failed", { version: job.to })}</strong>
          <span>{errorText(job.error)}</span>
          <span className="hint">{t("update.log", { path: job.log })}</span>
        </div>
        <button type="button" className="btn small" onClick={dismiss}>
          {t("update.dismiss")}
        </button>
        {update.available && update.installable && (
          <button type="button" className="btn small primary" onClick={openDialog}>
            {t("update.retry")}
          </button>
        )}
      </div>
    );
  }

  if (job?.restart_needed) {
    return (
      <div className="update-bar" role="status">
        <div className="update-text">
          <strong>{t("update.restart_backend", { version: job.to })}</strong>
          <span className="hint">{t("update.restart_backend_hint")}</span>
        </div>
      </div>
    );
  }

  // Only seen when starting itself again has changed nothing.
  if (outdated) {
    return (
      <div className="update-bar" role="status">
        <div className="update-text">
          <strong>{t("update.restart_window")}</strong>
          <span className="hint">{t("update.restart_window_hint", { version })}</span>
          {restartError && <span className="error-text">{restartError}</span>}
        </div>
        <button
          type="button"
          className="btn small primary"
          onClick={() => {
            restartWindow().catch((cause: unknown) => setRestartError(String(cause)));
          }}
        >
          {t("update.restart")}
        </button>
      </div>
    );
  }

  if (job?.phase === "done") {
    return (
      <div className="update-bar" role="status">
        <div className="update-text">
          <strong>{t("update.done", { version: job.to })}</strong>
        </div>
        <button type="button" className="btn small" onClick={dismiss}>
          {t("update.dismiss")}
        </button>
      </div>
    );
  }

  return null;
}

/** The card on the System page: the switch, and looking by hand. */
export function UpdateCard() {
  const { t } = useTranslation();
  const errorText = useErrorText();
  const update = useStore((s) => s.update);
  const enabled = useStore((s) => s.settings?.update_check ?? true);
  const saveSettings = useStore((s) => s.saveSettings);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  if (!update) return null;
  const offered = update.available;

  const toggle = async (on: boolean) => {
    setSaving(true);
    setError("");
    try {
      await saveSettings({ update_check: on });
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setSaving(false);
    }
  };

  const check = async () => {
    setChecking(true);
    setError("");
    try {
      useStore.setState({ update: await api.checkUpdate() });
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="card">
      <header>
        <h3>{t("update.title")}</h3>
      </header>
      <div className="row">
        <label htmlFor="update-check">{t("update.auto")}</label>
        <div className="control">
          <input
            id="update-check"
            type="checkbox"
            checked={enabled}
            disabled={saving}
            onChange={(e) => void toggle(e.target.checked)}
          />
          <div className="hint">{t("update.auto_hint")}</div>
        </div>
      </div>
      <div className="row">
        <label>{t("about.version")}</label>
        <div className="control">
          <div>
            {offered
              ? t("update.available", { version: offered.version })
              : update.checked_at
                ? t("update.up_to_date", { version: update.current })
                : t("update.installed", { version: update.current })}
          </div>
          <div className="inline update-actions">
            <button type="button" className="btn small" disabled={checking} onClick={() => void check()}>
              {checking ? t("update.checking") : t("update.check")}
            </button>
            {offered && (
              <button type="button" className="btn small primary" onClick={openDialog}>
                {t("update.whats_new")}
              </button>
            )}
          </div>
          {error && <div className="hint warn">{error}</div>}
        </div>
      </div>
    </div>
  );
}
