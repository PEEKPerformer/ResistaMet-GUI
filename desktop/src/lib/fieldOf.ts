// One setting of a mode's screen: what the screen calls it, and what the
// schema says of it.

import { FIELD_META, MODE_MODEL, type FieldMeta, type Mode } from "../generated/settings.ts";
import { MODE_FIELDS, TIMING_FIELDS, type FieldSpec } from "./fields.ts";

export function specOf(mode: Mode, key: string): FieldSpec {
  const spec = [...MODE_FIELDS[mode].flatMap((group) => group.fields), ...TIMING_FIELDS].find((field) => field.key === key);
  if (!spec) throw new Error(`${mode} has no field ${key}`);
  return spec;
}

export function metaOf(mode: Mode, key: string): FieldMeta {
  return FIELD_META[MODE_MODEL[mode]]?.[key] ?? FIELD_META.InstrumentSettings?.[key] ?? FIELD_META.AuxSensorSettings?.[key] ?? {};
}
