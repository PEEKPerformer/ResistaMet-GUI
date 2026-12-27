// What a person changed of a stored profile and is not stored yet. A plain
// patch: section, key, value, and only the keys that differ.

export type Sections = Record<string, Record<string, unknown>>;

export const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);

/** `edits` with one value set. Setting back what is stored is no edit. */
export function withEdit(edits: Sections, stored: Sections, section: string, key: string, value: unknown): Sections {
  const { [key]: _, ...others } = edits[section] ?? {};
  const values = same(stored[section]?.[key], value) && key in (stored[section] ?? {}) ? others : { ...others, [key]: value };
  const { [section]: __, ...rest } = edits;
  return Object.keys(values).length > 0 ? { ...rest, [section]: values } : rest;
}

/** The edits left once `sent` has been stored: a value changed again since,
 *  while the request was out, is still to be stored. */
export function editsAfter(edits: Sections, sent: Sections, stored: Sections): Sections {
  let left: Sections = {};
  for (const { section, key, value } of listed(edits)) {
    const answered = key in (sent[section] ?? {}) && same(sent[section]![key], value);
    if (!answered) left = withEdit(left, stored, section, key, value);
  }
  return left;
}

export function listed(edits: Sections): { section: string; key: string; value: unknown }[] {
  return Object.entries(edits).flatMap(([section, values]) => Object.entries(values).map(([key, value]) => ({ section, key, value })));
}

/** How this PC reaches its instrument: keys of `measurement` that describe the
 *  machine, not the operator. */
export interface Wiring {
  gpib_address: string;
  visa_library: string;
  gpib_interface: string;
}

export function wiringOf(measurement: Record<string, unknown> | undefined): Wiring {
  const text = (key: keyof Wiring) => String(measurement?.[key] ?? "").trim();
  return { gpib_address: text("gpib_address"), visa_library: text("visa_library"), gpib_interface: text("gpib_interface") };
}
