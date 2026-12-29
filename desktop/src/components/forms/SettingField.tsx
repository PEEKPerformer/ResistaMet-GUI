// One setting as a field, whatever its type: bounds, choices and defaults come
// from the schema (FIELD_META), its name and unit from the field tables. A
// setting the instrument ignores for now, or that does not apply, is the
// caller's to leave out (`shown`).

import type { ReactNode } from "react";
import type { FieldMeta } from "../../generated/settings";
import type { FieldGroup, FieldSpec } from "../../lib/fields";
import { THICKNESS } from "../../lib/thickness";
import { FixedField, NumberField, Segmented, Select, Switch } from "../../ui";
import { CommitField } from "./CommitField";
import { ThicknessField } from "./ThicknessField";

export interface SettingFieldProps {
  spec: FieldSpec;
  meta: FieldMeta;
  value: unknown;
  onChange: (value: unknown) => void;
  invalid?: boolean | undefined;
  disabled?: boolean | undefined;
  /** The value of the field `spec.zeroLike` names. */
  zeroLike?: number | undefined;
  /** How many figures a number's field is wide, and how many it shows. */
  figures?: number | undefined;
  digits?: number | undefined;
}

/** As many as fit beside each other; more go in a list. */
const IN_SIGHT = 3;

export function SettingField(props: SettingFieldProps): ReactNode {
  const { spec, meta, value, onChange, invalid, disabled, zeroLike, figures = 6, digits } = props;
  const { label } = spec;
  if (spec.key in THICKNESS) return <ThicknessField {...props} />;
  if (meta.enum) {
    const options = meta.enum.map((option) => ({ value: String(option), label: spec.options?.[String(option)] ?? String(option) }));
    const chosen = String(value ?? meta.default ?? "");
    if (options.length === 1) return <FixedField label={label} value={options[0]!.label} />;
    if (options.length > IN_SIGHT) return <Select label={label} options={options} value={chosen} onChange={onChange} disabled={disabled} />;
    return <Segmented label={label} options={options} value={chosen} onChange={onChange} disabled={disabled} />;
  }
  if (meta.type === "boolean") return <Switch label={label} checked={Boolean(value ?? meta.default)} onChange={onChange} disabled={disabled} />;
  if (meta.type === "string") {
    return <CommitField label={label} figures={34} value={String(value ?? meta.default ?? "")} onChange={onChange} invalid={invalid} disabled={disabled} />;
  }
  const byDefault = typeof meta.default === "number" ? meta.default : null;
  return (
    <NumberField
      label={label}
      figures={figures}
      digits={digits}
      value={typeof value === "number" && Number.isFinite(value) ? value : meta.nullable ? null : (byDefault ?? 0)}
      min={meta.exclusiveMin !== undefined ? meta.exclusiveMin + Number.EPSILON : meta.min}
      max={meta.max}
      unit={spec.unit}
      zeroLike={zeroLike ?? byDefault}
      integer={meta.type === "integer"}
      nullable={Boolean(meta.nullable)}
      placeholder={meta.nullable ? "none" : undefined}
      invalid={invalid === true}
      disabled={disabled === true}
      onChange={onChange}
    />
  );
}

/** The fields that apply with these values: a circle has no width to ask for. */
export function applying<Group extends FieldGroup | { fields: FieldSpec[] }>(group: Group, valueOf: (key: string) => unknown): FieldSpec[] {
  return group.fields.filter(({ showWhen }) => showWhen === undefined || showWhen.in.includes(valueOf(showWhen.key)));
}
