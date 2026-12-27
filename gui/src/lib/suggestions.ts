/**
 * What a row of a list offers while it is edited: a `list` field whose manifest
 * names an `options_source` gets its values from the server, and the row
 * narrows them down to what was typed. Free text stays possible.
 */

export interface Suggestion {
  value: string;
  label: string;
}

/** The field's values with their labels, without the empty first one. */
export function suggestionsOf(field: {
  options: string[] | null;
  option_labels?: string[] | null;
}): Suggestion[] {
  return (field.options ?? [])
    .map((value, index) => ({ value, label: field.option_labels?.[index] || value }))
    .filter((entry) => entry.value !== "");
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/**
 * The suggestions for one row: not what another row has, and only what
 * contains the text, those that begin with it first. A row that already holds
 * one of them offers all, so it can be changed without clearing it.
 */
export function suggest(all: Suggestion[], text: string, others: string[]): Suggestion[] {
  const free = all.filter((entry) => !others.some((other) => same(other, entry.value)));
  const wanted = text.trim().toLowerCase();
  if (wanted === "" || all.some((entry) => same(entry.value, text))) return free;
  const at = (entry: Suggestion) => {
    const label = entry.label.toLowerCase().indexOf(wanted);
    return label >= 0 ? label : entry.value.toLowerCase().indexOf(wanted);
  };
  const found = free.filter((entry) => at(entry) >= 0);
  return [...found.filter((entry) => at(entry) === 0), ...found.filter((entry) => at(entry) > 0)];
}
