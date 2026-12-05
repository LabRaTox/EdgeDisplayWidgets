import { useTranslation } from "react-i18next";

import type { Edge } from "../lib/gridTracks";
import { pick } from "../lib/localized";
import { useStore } from "../store";
import type { WidgetPlacement } from "../types";
import { Field, applies } from "./Field";
import { Modal } from "./Modal";
import { ModuleSettingsFields, useModuleSettingsDraft } from "./ModuleSettings";
import { CardIcon } from "./WidgetsView";

/**
 * Everything about the widget in one space, in two parts that are saved in
 * different places, and say so:
 *
 *   - This space: the variant and the options the widget declares per tile
 *     (the GPU's card, a clock's zone). They belong to the layout, edit its
 *     draft directly, and are saved with the page like a drag is.
 *   - Plugin settings: the module's own settings, the same form the Plugins
 *     page shows. Every space with this widget shares them, so they have
 *     their own Save here.
 *
 * Keyed by widget id where it is used: choosing another widget opens a fresh
 * dialog with that widget's plugin settings.
 */
/** What the pin switch needs to know about this space and the others. */
export interface PinState {
  /** The edge this space runs along in full on its page, or null. */
  edge: Edge | null;
  /** Another space that is pinned already: one strip at a time. */
  elsewhere: { name: string; page: string } | null;
}

export function WidgetConfigDialog({
  placement,
  pin,
  onEdit,
  onChangeWidget,
  onClose,
}: {
  placement: WidgetPlacement;
  pin: PinState;
  onEdit: (update: (w: WidgetPlacement) => WidgetPlacement, key?: string) => void;
  onChangeWidget: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const widgetMeta = useStore((s) => s.widgetMeta);
  const widgetOptions = useStore((s) => s.widgetOptions);
  const widgetVariants = useStore((s) => s.widgetVariants);

  const id = placement.id;
  const meta = id ? widgetMeta[id] : undefined;
  const name = id ? pick(meta?.name, id) : t("layout.empty_space");
  const modules = meta?.modules ?? [];
  const form = useModuleSettingsDraft(modules);
  const options = id ? (widgetOptions[id] ?? []) : [];
  const variants = id ? (widgetVariants[id] ?? []) : [];

  /** Ask before plugin settings that were not saved are left behind. */
  const leave = async (then: () => void) => {
    if (form.dirty && window.confirm(t("widgets.save_on_close"))) {
      if (!(await form.save())) return;
    }
    then();
  };

  return (
    <Modal
      title={t("layout.configure_title", { name })}
      width={640}
      onClose={() => void leave(onClose)}
      footer={
        <button type="button" className="btn primary" onClick={() => void leave(onClose)}>
          {t("layout.done")}
        </button>
      }
    >
      <section className="config-section">
        <header>
          <h3>{t("layout.this_space")}</h3>
          <span className="muted">
            {t("layout.space_where", {
              col: placement.col,
              row: placement.row,
              cols: placement.colspan,
              rows: placement.rowspan,
            })}
          </span>
        </header>
        <p className="hint">{t("layout.this_space_help")}</p>

        <div className="row">
          <label>{t("layout.widget")}</label>
          <div className="control inline">
            {meta && (
              <CardIcon
                name={name}
                accent={meta.accent}
                symbol={meta.symbol}
                iconUrl={meta.icon_url}
              />
            )}
            <strong>{name}</strong>
            <span className="spacer" />
            <button type="button" className="btn small" onClick={() => void leave(onChangeWidget)}>
              {t(id ? "layout.change_widget" : "layout.add_widget_here")}
            </button>
          </div>
        </div>

        {variants.length > 0 && (
          <div className="row">
            <label>{t("layout.variant")}</label>
            <div className="control">
              <VariantPicker
                value={placement.variant ?? ""}
                options={variants}
                onChange={(value) => onEdit((w) => ({ ...w, variant: value || null }))}
              />
              <div className="hint">{t("layout.variant_help")}</div>
            </div>
          </div>
        )}

        {options
          .filter((field, _, all) => applies(field, all, (key) => placement.options?.[key]))
          .map((field) => (
            <Field
              key={field.key}
              field={field}
              value={placement.options?.[field.key] ?? field.default}
              onChange={(value) =>
                onEdit(
                  (w) => ({ ...w, options: { ...(w.options ?? {}), [field.key]: value } }),
                  `config-${field.key}`,
                )
              }
            />
          ))}

        {meta?.pinnable && <PinSwitch placement={placement} pin={pin} onEdit={onEdit} />}

        {id && variants.length === 0 && options.length === 0 && !meta?.pinnable && (
          <p className="hint">{t("layout.no_tile_options")}</p>
        )}
      </section>

      {modules.length > 0 && (
        <section className="config-section">
          <header>
            <h3>{t("layout.plugin_settings")}</h3>
            <span className="spacer" />
            {/* With several modules every block has its own switch. */}
            {modules.length === 1 && (
              <label className="switch" title={t("widgets.enabled")}>
                <input
                  type="checkbox"
                  checked={form.draft[modules[0]]?.enabled ?? true}
                  onChange={(e) =>
                    form.edit(modules[0], { ...form.draft[modules[0]]!, enabled: e.target.checked })
                  }
                />
                <span />
              </label>
            )}
          </header>
          <p className="hint">{t("layout.plugin_settings_help", { name })}</p>
          <ModuleSettingsFields
            modules={modules}
            page={meta?.settings_page ? { plugin: id, version: meta.version } : null}
            form={form}
          />
          <div className="config-save">
            {form.state === "saved" && !form.dirty && (
              <span className="hint">{t("common.saved")}</span>
            )}
            {form.error && <span className="error-text">{form.error}</span>}
            <button
              type="button"
              className="btn"
              disabled={!form.dirty || form.state === "saving"}
              onClick={() => void form.save()}
            >
              {form.state === "saving" ? t("common.saving") : t("layout.save_plugin_settings")}
            </button>
          </div>
        </section>
      )}
    </Modal>
  );
}

/**
 * Pin to every page: the tile stays put while the pages swipe.
 *
 * Only a space along a whole edge of its page can pin, and only one tile at
 * a time, so the switch is greyed out otherwise and says why. A space marked
 * as pinned that no longer qualifies (moved off the edge, say) keeps its
 * switch, so the mark can still be taken off.
 */
function PinSwitch({
  placement,
  pin,
  onEdit,
}: {
  placement: WidgetPlacement;
  pin: PinState;
  onEdit: (update: (w: WidgetPlacement) => WidgetPlacement, key?: string) => void;
}) {
  const { t } = useTranslation();
  const on = placement.pinned === true;
  const blocked = !pin.edge || pin.elsewhere !== null;
  const hint = !pin.edge
    ? t(on ? "layout.pin_off_edge" : "layout.pin_needs_edge")
    : pin.elsewhere
      ? t("layout.pin_taken", pin.elsewhere)
      : t("layout.pin_help", { edge: t(`layout.edge_${pin.edge}`) });
  return (
    <div className="row">
      <label htmlFor="space-pin">{t("layout.pin")}</label>
      <div className="control">
        <input
          id="space-pin"
          type="checkbox"
          checked={on}
          disabled={blocked && !on}
          onChange={(e) =>
            onEdit((w) => {
              const { pinned: _pinned, ...rest } = w;
              return e.target.checked ? { ...rest, pinned: true } : rest;
            })
          }
        />
        <div className={`hint${blocked && on ? " warn" : ""}`}>{hint}</div>
      </div>
    </div>
  );
}

/**
 * The display variant of one widget.
 *
 * The options come from the widget's own manifest (`variants` in
 * `widgets/<id>.json`), read by the backend, so this offers exactly what the
 * widget can do rather than a name that has to be remembered correctly.
 *
 * A value that is not on the list is kept as an option regardless. Widgets
 * lose and gain variants as they are edited, and dropping an unknown one
 * silently would rewrite a layout on the next save without anyone asking for
 * it.
 */
export function VariantPicker({
  value,
  options,
  onChange,
}: {
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation();
  const known = value === "" || options.includes(value);
  return (
    <select
      value={value}
      title={t("layout.variant_help")}
      style={{ width: 130 }}
      disabled={options.length === 0 && known}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">{t("layout.variant_none")}</option>
      {options.map((name) => (
        <option key={name} value={name}>
          {t([`layout.variant_${name}`, name])}
        </option>
      ))}
      {!known && (
        <option value={value}>{t("layout.variant_unknown", { name: value })}</option>
      )}
    </select>
  );
}
