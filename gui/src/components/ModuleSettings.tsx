import { type ComponentType, useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError } from "../api/client";
import { useStore } from "../store";
import type { ModuleSettings } from "../types";
import { withoutBlankEntries } from "../lib/listFields";
import { Field, applies, readPath, writePath } from "./Field";
import { PluginSettingsFrame } from "./PluginSettingsFrame";
import { WeatherPlaceField } from "./WeatherPlace";

/**
 * Settings a list of independent fields cannot express, shown above a
 * module's fields: the weather's place is one search that writes a name and
 * two coordinates together.
 */
const MODULE_EXTRAS: Record<
  string,
  ComponentType<{ value: ModuleSettings; onChange: (next: ModuleSettings) => void }>
> = {
  weather: WeatherPlaceField,
};

/**
 * The settings of a widget's modules, as a draft with its own save.
 *
 * Shared by the dialog on the Plugins page and the layout designer's
 * Configure dialog, so both show exactly the same fields: the interval and
 * whatever each module declares in its `settings_schema`, plus the plugin's
 * own settings page if it has one.
 */
export function useModuleSettingsDraft(modules: string[]) {
  const settings = useStore((s) => s.settings);
  const schemas = useStore((s) => s.schemas);
  const saveSettings = useStore((s) => s.saveSettings);
  const [draft, setDraft] = useState<Record<string, ModuleSettings>>(() =>
    Object.fromEntries(
      modules.map((m) => [m, settings?.modules[m] ?? { enabled: true, interval: null }]),
    ),
  );
  const [dirty, setDirty] = useState(false);
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState("");

  const edit = (name: string, next: ModuleSettings) => {
    setDraft((current) => ({ ...current, [name]: next }));
    setDirty(true);
    setState("idle");
  };

  const save = async (): Promise<boolean> => {
    setState("saving");
    setError("");
    // Blank lines a list kept while it was edited go now.
    const cleaned = Object.fromEntries(
      Object.entries(draft).map(([name, value]) => [
        name,
        withoutBlankEntries(
          value,
          (schemas[name] ?? []).filter((f) => f.type === "list").map((f) => f.key),
        ),
      ]),
    );
    try {
      await saveSettings({ modules: cleaned });
      setDraft(cleaned);
      setDirty(false);
      setState("saved");
      return true;
    } catch (exc) {
      setError(exc instanceof ApiError || exc instanceof Error ? exc.message : String(exc));
      setState("idle");
      return false;
    }
  };

  return { draft, dirty, state, error, edit, save };
}

export type ModuleSettingsDraft = ReturnType<typeof useModuleSettingsDraft>;

export function ModuleSettingsFields({
  modules,
  page,
  form,
}: {
  modules: string[];
  /** The plugin's own settings page, shown under the first module's fields. */
  page: { plugin: string; version: string } | null;
  form: ModuleSettingsDraft;
}) {
  const { t } = useTranslation();
  const schemas = useStore((s) => s.schemas);
  const { draft, edit } = form;

  return (
    <>
      {modules.length > 1 && <p className="hint">{t("widgets.shared_module_hint")}</p>}
      {modules.map((name) => {
        const current = draft[name]!;
        const schema = schemas[name] ?? [];
        const Extra = MODULE_EXTRAS[name];
        return (
          <section key={name} className="module-block">
            {modules.length > 1 && (
              <header className="module-block-head">
                <h3>{t("widgets.module_named", { name })}</h3>
                <label className="switch" title={t("widgets.enabled")}>
                  <input
                    type="checkbox"
                    checked={current.enabled}
                    onChange={(e) => edit(name, { ...current, enabled: e.target.checked })}
                  />
                  <span />
                </label>
              </header>
            )}
            {Extra && <Extra value={current} onChange={(next) => edit(name, next)} />}
            <div className="row">
              <label htmlFor={`${name}-interval`}>{t("modules.interval")}</label>
              <div className="control">
                <div className="inline">
                  <input
                    id={`${name}-interval`}
                    type="number"
                    min={0.05}
                    step={0.05}
                    value={current.interval ?? ""}
                    placeholder={t("modules.interval_default")}
                    onChange={(e) =>
                      edit(name, {
                        ...current,
                        interval: e.target.value === "" ? null : Number(e.target.value),
                      })
                    }
                  />
                  <span className="muted">{t("modules.interval_seconds")}</span>
                </div>
                <div className="hint">{t("modules.interval_help")}</div>
              </div>
            </div>
            {schema
              .filter((field) => applies(field, schema, (key) => readPath(current, key)))
              .map((field) => (
                <Field
                  key={field.key}
                  field={field}
                  // Unset in the config: the module uses its default, so show that.
                  value={readPath(current, field.key) ?? field.default}
                  onChange={(value) =>
                    edit(name, writePath(current, field.key, value) as ModuleSettings)
                  }
                />
              ))}
            {page && name === modules[0] && (
              <PluginSettingsFrame
                plugin={page.plugin}
                version={page.version}
                module={name}
                value={current}
                onChange={(next) => edit(name, next)}
              />
            )}
          </section>
        );
      })}
    </>
  );
}
