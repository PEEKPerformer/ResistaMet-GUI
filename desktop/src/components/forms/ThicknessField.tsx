// The film's thickness, the same field on every screen and in Settings. Empty:
// not given, and the run gives a sheet resistance only. The first number is
// typed with its unit; after that the unit stands beside it.

import { exact, fromCm, lengthUnit, THICKNESS, THICKNESS_UNITS, toCm } from "../../lib/thickness";
import { NumberField } from "../../ui";
import type { SettingFieldProps } from "./SettingField";

export function ThicknessField({ spec, meta, value, onChange, invalid = false, disabled = false }: SettingFieldProps) {
  const perCm = THICKNESS[spec.key]!;
  const cm = typeof value === "number" ? value / perCm : 0;
  const unit = lengthUnit(cm);
  return (
    <NumberField
      label={spec.label}
      unit={unit}
      ask={THICKNESS_UNITS}
      value={cm > 0 ? fromCm(cm, unit) : null}
      min={0}
      max={meta.max === undefined ? undefined : fromCm(meta.max / perCm, unit)}
      nullable
      placeholder="not given"
      figures={6}
      invalid={invalid}
      disabled={disabled}
      onChange={(next) => onChange(next === null ? 0 : exact(toCm(next, unit) * perCm))}
    />
  );
}
