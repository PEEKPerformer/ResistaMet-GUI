// The film's thickness, in the unit of its size. Empty: not given, and the
// run gives a sheet resistance only.

import { metaOf } from "../../lib/fieldOf";
import { fromCm, lengthUnit, toCm } from "../../lib/thickness";
import { NumberField } from "../../ui";
import { differs, Marked, refuses, type Settings } from "../shared/SettingField";

const KEY = "vdp_thickness_cm";

export function ThicknessField({ settings }: { settings: Settings }) {
  const stored = settings.overrides[KEY];
  const cm = typeof stored === "number" ? stored : 0;
  const unit = lengthUnit(cm);
  const { max } = metaOf("vdp", KEY);
  return (
    <Marked on={differs(settings, KEY)}>
      <NumberField
        label="Thickness"
        unit={unit}
        value={cm > 0 ? fromCm(cm, unit) : null}
        min={0}
        max={max === undefined ? undefined : fromCm(max, unit)}
        nullable
        placeholder="not given"
        figures={6}
        invalid={refuses(settings, KEY)}
        onChange={(value) => settings.onChange(KEY, value === null ? 0 : toCm(value, unit))}
      />
    </Marked>
  );
}
