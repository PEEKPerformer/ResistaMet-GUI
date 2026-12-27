// What a setting does, for a person. The text is the schema's, which is
// written for a client of the API and names settings and choices by their
// keys; here they get the names the screen uses.

import { FIELD_META, type Mode } from "../generated/settings.ts";
import { MODE_FIELDS, MODE_LABEL, type FieldSpec } from "./fields.ts";
import { sentence } from "./format.ts";
import { PROFILE_GROUPS } from "./profileFields.ts";

const SPECS: FieldSpec[] = [
  ...(Object.keys(MODE_FIELDS) as Mode[]).flatMap((mode) => MODE_FIELDS[mode].flatMap((group) => group.fields)),
  ...PROFILE_GROUPS.flatMap((group) => group.specs),
];

const quoted = (text: string) => `“${text}”`;

/** Keys, and choices that do not read as words, by what the screen calls them. */
const NAMES = new Map<string, string>([
  ...SPECS.flatMap(({ options = {} }) =>
    Object.entries(options).filter(([value]) => /_/.test(value)).map(([value, label]): [string, string] => [value, quoted(label)]),
  ),
  ...SPECS.map(({ key, label }): [string, string] => [key, quoted(label)]),
  ...Object.entries(MODE_LABEL).map(([mode, label]): [string, string] => [mode, mode.includes("_") ? label : mode]),
]);

const WORDS: [RegExp, string][] = [
  [/raises the prompt \w+ \(proceed \/ abort\)/, "asks whether to go on"],
  [/\btrue:/g, "on:"],
  [/\bfalse:/g, "off:"],
  [/\b(None|null) =/g, "empty ="],
];

export function explain(model: string, key: string): string | null {
  const text = FIELD_META[model]?.[key]?.description;
  if (text === undefined) return null;
  const choices = Object.entries(SPECS.find((spec) => spec.key === key)?.options ?? {});
  const said = [
    // Each choice by its own name, where the text goes through them.
    (all: string) => choices.reduce((t, [value, label]) => t.replace(`${value}:`, `${label}:`), all),
    (all: string) => WORDS.reduce((t, [from, to]) => t.replace(from, to), all),
    // Only whole names: a file's params.test_current_A is what the file calls it.
    (all: string) => all.replace(/(?<![\w.])[a-z]+(?:_[a-z0-9]+)+(?!\w)/g, (name) => NAMES.get(name) ?? name),
  ].reduce((all, change) => change(all), text);
  return sentence(said);
}
