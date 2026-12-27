// Where a new default will not be seen: a value the operator dialled in on a
// measurement's own screen stays there until it is taken back.

import type { Mode } from "../generated/settings.ts";
import { MODE_FIELDS } from "./fields.ts";
import { tabOf, same, type AllTabs } from "./overridesModel.ts";

export interface DialledIn {
  mode: Mode;
  value: unknown;
}

/** The modes whose screens have a value of their own for `key`, other than
 *  the default beside them. */
export function dialledIn(all: AllTabs, user: string, key: string, byDefault: unknown): DialledIn[] {
  return (Object.keys(MODE_FIELDS) as Mode[]).flatMap((mode) => {
    const tab = tabOf(all, user, mode);
    if (tab === undefined || !(tab.edited ?? []).includes(key) || !(key in tab.values)) return [];
    const value = tab.values[key];
    return same(value, byDefault) ? [] : [{ mode, value }];
  });
}
