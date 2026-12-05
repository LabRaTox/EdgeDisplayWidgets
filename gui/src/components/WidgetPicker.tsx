import { useState } from "react";
import { useTranslation } from "react-i18next";

import { pick } from "../lib/localized";
import { useStore } from "../store";
import { Modal } from "./Modal";
import { CardIcon } from "./WidgetsView";

/**
 * Choose one of the installed widgets for a space: a filter on top, then
 * every widget with its icon and one-line summary. The ones already on this
 * page say so, which is what decides most picks on a 2560-pixel strip.
 */
export function WidgetPicker({
  title,
  current,
  onPage,
  onPick,
  onClose,
}: {
  title: string;
  /** The widget the space holds now, marked in the list. */
  current?: string;
  onPage: Set<string>;
  onPick: (id: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const widgets = useStore((s) => s.widgets);
  const widgetMeta = useStore((s) => s.widgetMeta);
  const [filter, setFilter] = useState("");

  const needle = filter.trim().toLowerCase();
  const entries = widgets
    .map((id) => ({ id, meta: widgetMeta[id], name: pick(widgetMeta[id]?.name, id) }))
    .filter(
      ({ id, meta, name }) =>
        !needle ||
        `${id} ${name} ${pick(meta?.summary)}`.toLowerCase().includes(needle),
    )
    .sort((a, b) => a.name.localeCompare(b.name));

  return (
    <Modal title={title} width={560} onClose={onClose}>
      <input
        autoFocus
        type="search"
        placeholder={t("layout.picker_filter")}
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && entries.length === 1) onPick(entries[0].id);
        }}
      />
      <div className="widget-picker">
        {entries.length === 0 && <div className="hint">{t("layout.picker_none")}</div>}
        {entries.map(({ id, meta, name }) => (
          <button
            key={id}
            type="button"
            className={`widget-pick ${id === current ? "current" : ""}`}
            onClick={() => onPick(id)}
          >
            <CardIcon
              name={name}
              accent={meta?.accent ?? ""}
              symbol={meta?.symbol ?? ""}
              iconUrl={meta?.icon_url ?? ""}
            />
            <span className="widget-pick-text">
              <span className="widget-pick-name">
                {name}
                {id === current && <span className="badge">{t("layout.picker_current")}</span>}
                {id !== current && onPage.has(id) && (
                  <span className="badge">{t("layout.picker_on_page")}</span>
                )}
              </span>
              {meta && <span className="muted">{pick(meta.summary)}</span>}
            </span>
          </button>
        ))}
      </div>
    </Modal>
  );
}
