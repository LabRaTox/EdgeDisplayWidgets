import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { listText } from "../lib/listFields";
import { pick } from "../lib/localized";
import { suggest, suggestionsOf, type Suggestion } from "../lib/suggestions";
import { addable, choicesFor, chosenItems, stripItemWidgets } from "../lib/stripItems";
import { useStore } from "../store";
import type { SettingField } from "../types";

/**
 * The mask the backend substitutes for a stored secret. Sending it back
 * unchanged means "leave the stored value alone", which is exactly what
 * should happen when nobody typed in the field.
 */
const SECRET_MASK = "***";

/** Read a dotted path like "govee.api_key" out of a module's settings. */
export function readPath(source: Record<string, unknown>, key: string): unknown {
  return key.split(".").reduce<unknown>((value, part) => {
    if (value && typeof value === "object") {
      return (value as Record<string, unknown>)[part];
    }
    return undefined;
  }, source);
}

/** Write a dotted path, creating the intermediate objects it needs. */
export function writePath(
  source: Record<string, unknown>,
  key: string,
  value: unknown,
): Record<string, unknown> {
  const parts = key.split(".");
  const head = parts[0]!;
  if (parts.length === 1) return { ...source, [head]: value };
  const nested = (source[head] ?? {}) as Record<string, unknown>;
  return { ...source, [head]: writePath(nested, parts.slice(1).join("."), value) };
}

/**
 * One input, decided by a schema rather than written out here. That is the
 * whole point: a module gains an editable option by declaring it in
 * `settings_schema`, a widget by declaring it in its manifest, and this
 * window renders both without a line of code changing.
 *
 * Used by the layout editor for widget options and by the widget page for
 * module settings.
 */
/**
 * Whether a field applies, given the values of the fields beside it. A field
 * with `depends_on` is shown only while each named field has the given value,
 * or one of the given values when a list is named. Unset fields count with
 * their default.
 */
export function applies(
  field: SettingField,
  fields: SettingField[],
  valueOf: (key: string) => unknown,
): boolean {
  if (!field.depends_on) return true;
  return Object.entries(field.depends_on).every(([key, wanted]) => {
    const other = fields.find((f) => f.key === key);
    const current = valueOf(key) ?? other?.default;
    return Array.isArray(wanted) ? wanted.includes(current) : current === wanted;
  });
}

export function Field({
  field,
  value,
  onChange,
}: {
  field: SettingField;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  const { t } = useTranslation();
  const label = t(field.label_key, { defaultValue: field.key });
  const help = field.help_key ? t(field.help_key, { defaultValue: "" }) : "";
  const id = `field-${field.label_key}`;

  let control: React.ReactNode;
  switch (field.type) {
    case "bool":
      control = (
        <input
          id={id}
          type="checkbox"
          checked={Boolean(value)}
          onChange={(e) => onChange(e.target.checked)}
        />
      );
      break;
    case "int":
    case "float":
      control = (
        <input
          id={id}
          type="number"
          value={value === null || value === undefined ? "" : String(value)}
          min={field.min ?? undefined}
          max={field.max ?? undefined}
          step={field.step ?? (field.type === "int" ? 1 : "any")}
          onChange={(e) =>
            onChange(e.target.value === "" ? null : Number(e.target.value))
          }
        />
      );
      break;
    case "select":
      control = (
        <select id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
          {(field.options ?? []).map((option, index) => (
            <option key={option} value={option}>
              {/*
                * The value doubles as the label unless the schema says
                * otherwise: a sensor id reads as `hwmon3/k10temp:1`, which is
                * the right thing to store and the wrong thing to show.
                */}
              {field.option_labels?.[index] ??
                (field.option_label_keys?.[index]
                  ? t(field.option_label_keys[index], { defaultValue: option })
                  : option)}
            </option>
          ))}
        </select>
      );
      break;
    case "color":
      /*
       * An empty value is not a colour but the absence of one, and a colour
       * well cannot show that: it would sit on black and look like a choice
       * nobody made. So the well falls back to a neutral swatch and the cross
       * next to it puts the field back to empty, which is what "use the
       * theme's colour" looks like.
       */
      control = (
        <span className="control inline">
          <input
            id={id}
            type="color"
            value={String(value || "#808080")}
            onChange={(e) => onChange(e.target.value)}
          />
          {value ? (
            <button
              className="btn small ghost"
              type="button"
              title={t("common.reset")}
              onClick={() => onChange("")}
            >
              ✕
            </button>
          ) : null}
        </span>
      );
      break;
    case "list":
      control = (
        <ListField
          values={Array.isArray(value) ? value.map(listText) : []}
          suggestions={suggestionsOf(field)}
          placeholder={
            field.placeholder_key ? t(field.placeholder_key, { defaultValue: "" }) : undefined
          }
          onChange={onChange}
        />
      );
      break;
    case "strip_items":
      control = <StripItemsField value={chosenItems(value)} onChange={onChange} />;
      break;
    default:
      control = (
        <input
          id={id}
          type={field.secret ? "password" : "text"}
          value={String(value ?? "")}
          placeholder={
            field.placeholder_key ? t(field.placeholder_key, { defaultValue: "" }) : undefined
          }
          onChange={(e) => onChange(e.target.value)}
          onFocus={(e) => {
            // A masked secret is not a value anyone wants to edit character by
            // character. Selecting it lets typing replace it and Backspace
            // clear it, while just clicking in and out keeps the mask and
            // therefore the stored secret. Clearing it here would erase the
            // secret on the next save of anything else.
            if (field.secret && e.target.value === SECRET_MASK) e.target.select();
          }}
        />
      );
  }

  return (
    <div className="row">
      <label htmlFor={id}>{label}</label>
      <div className="control">
        {control}
        {field.secret && value === SECRET_MASK && (
          <div className="hint">{t("modules.secret_unchanged")}</div>
        )}
        {help && <div className="hint">{help}</div>}
      </div>
    </div>
  );
}

/**
 * One line per entry, in order: the order can matter (the YouTube tiles follow
 * it), so entries move up and down. Blank lines stay while editing and are
 * dropped when the settings are saved (see `withoutBlankEntries`). A field
 * with an `options_source` suggests its values in every row.
 */
function ListField({
  values,
  suggestions,
  placeholder,
  onChange,
}: {
  values: string[];
  suggestions: Suggestion[];
  placeholder?: string;
  onChange: (value: string[]) => void;
}) {
  const { t } = useTranslation();
  // The row just added takes the focus and so opens its suggestions.
  const [added, setAdded] = useState(-1);
  const swap = (a: number, b: number) => {
    const next = [...values];
    [next[a], next[b]] = [next[b]!, next[a]!];
    onChange(next);
  };
  return (
    <div>
      {values.length === 0 && <div className="hint">{t("modules.list_empty")}</div>}
      {values.map((entry, index) => (
        <div className="list-row" key={index}>
          <SuggestInput
            value={entry}
            suggestions={suggest(suggestions, entry, values.filter((_, i) => i !== index))}
            placeholder={placeholder}
            autoFocus={index === added && suggestions.length > 0}
            onChange={(text) => onChange(values.map((v, i) => (i === index ? text : v)))}
          />
          {values.length > 1 && (
            <>
              <button
                className="btn small ghost"
                type="button"
                title={t("common.up")}
                disabled={index === 0}
                onClick={() => swap(index - 1, index)}
              >
                ↑
              </button>
              <button
                className="btn small ghost"
                type="button"
                title={t("common.down")}
                disabled={index === values.length - 1}
                onClick={() => swap(index, index + 1)}
              >
                ↓
              </button>
            </>
          )}
          <button
            className="btn small ghost"
            type="button"
            title={t("common.remove")}
            onClick={() => onChange(values.filter((_, i) => i !== index))}
          >
            ✕
          </button>
        </div>
      ))}
      <button
        className="btn small"
        type="button"
        style={{ marginTop: 6 }}
        onClick={() => {
          setAdded(values.length);
          onChange([...values, ""]);
        }}
      >
        {t("common.add")}
      </button>
    </div>
  );
}

/**
 * A text field with its suggestions below while it has the focus. They take
 * their own room instead of floating, so a dialog that scrolls does not cut
 * them off. The arrow keys and Enter work as well as a click.
 */
function SuggestInput({
  value,
  suggestions,
  placeholder,
  autoFocus,
  onChange,
}: {
  value: string;
  suggestions: Suggestion[];
  placeholder?: string;
  autoFocus: boolean;
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const list = useRef<HTMLDivElement>(null);
  const shown = open && suggestions.length > 0;

  useEffect(() => {
    list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const choose = (entry: Suggestion) => {
    onChange(entry.value);
    setOpen(false);
  };
  const show = () => {
    setActive(-1);
    setOpen(true);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (suggestions.length === 0) return;
      e.preventDefault();
      if (!open) return show();
      const step = e.key === "ArrowDown" ? 1 : -1;
      setActive(Math.max(0, Math.min(suggestions.length - 1, active + step)));
    } else if (e.key === "Enter" && shown && suggestions[active]) {
      e.preventDefault();
      choose(suggestions[active]);
    } else if (e.key === "Escape" && shown) {
      e.stopPropagation(); // closes the suggestions, not the dialog
      setOpen(false);
    }
  };

  return (
    <div className="suggest">
      <input
        value={value}
        placeholder={placeholder}
        autoFocus={autoFocus}
        role={suggestions.length > 0 ? "combobox" : undefined}
        aria-expanded={suggestions.length > 0 ? shown : undefined}
        onFocus={show}
        onClick={() => !open && show()}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        onChange={(e) => {
          onChange(e.target.value);
          show();
        }}
      />
      {shown && (
        <div className="suggest-list" role="listbox" ref={list}>
          {suggestions.map((entry, index) => (
            <button
              key={entry.value}
              type="button"
              role="option"
              tabIndex={-1}
              aria-selected={index === active}
              // The field keeps the focus, or the list would close first.
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(entry)}
            >
              {entry.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * The heartbeat strip's items: up to three widgets that offer one, in the
 * order the strip shows them. Each row picks among the widgets no other row
 * has; the last one adds a row while there is room.
 */
function StripItemsField({
  value,
  onChange,
}: {
  value: string[];
  onChange: (value: string[]) => void;
}) {
  const { t } = useTranslation();
  const widgetMeta = useStore((s) => s.widgetMeta);
  const available = stripItemWidgets(widgetMeta);
  const name = (id: string) => pick(widgetMeta[id]?.name, id);
  const swap = (a: number, b: number) => {
    const next = [...value];
    [next[a], next[b]] = [next[b]!, next[a]!];
    onChange(next);
  };
  const more = addable(value, available);

  if (available.length === 0 && value.length === 0) {
    return <div className="hint">{t("layout.strip_items.none")}</div>;
  }
  return (
    <div>
      {value.map((id, index) => (
        <div className="list-row" key={id}>
          <select
            value={id}
            onChange={(e) => onChange(value.map((v, i) => (i === index ? e.target.value : v)))}
          >
            {/* An item whose widget is gone stays listed until it is removed. */}
            {!available.includes(id) && <option value={id}>{name(id)}</option>}
            {choicesFor(index, value, available).map((option) => (
              <option key={option} value={option}>
                {name(option)}
              </option>
            ))}
          </select>
          {value.length > 1 && (
            <>
              <button
                className="btn small ghost"
                type="button"
                title={t("common.up")}
                disabled={index === 0}
                onClick={() => swap(index - 1, index)}
              >
                ↑
              </button>
              <button
                className="btn small ghost"
                type="button"
                title={t("common.down")}
                disabled={index === value.length - 1}
                onClick={() => swap(index, index + 1)}
              >
                ↓
              </button>
            </>
          )}
          <button
            className="btn small ghost"
            type="button"
            title={t("common.remove")}
            onClick={() => onChange(value.filter((_, i) => i !== index))}
          >
            ✕
          </button>
        </div>
      ))}
      {more.length > 0 && (
        <select
          value=""
          style={{ marginTop: 6 }}
          onChange={(e) => e.target.value && onChange([...value, e.target.value])}
        >
          <option value="">{t("layout.strip_items.add")}</option>
          {more.map((option) => (
            <option key={option} value={option}>
              {name(option)}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
