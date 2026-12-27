// The settings of the next sweep. Its range is one thing said in one of two
// ways, "from ... to ..." or "± ...", and its step and its number of points
// are two ways to say the other: typing either sets both.

import { useState, type ReactNode } from "react";
import { SettingsStrip, type StartReason } from "../../frame";
import { FIELD_META } from "../../generated/settings";
import {
  directions,
  isSymmetric,
  limitUnit,
  pointsOneWay,
  rangeEdit,
  reachOf,
  SAFE_RANGE,
  sourceUnit,
  sweepValues,
  type Held,
  type RangeEdit,
  type SweepSource,
} from "../../lib/sweep/plan";
import type { Overrides } from "../../lib/overridesModel";
import { Key, NumberField, Segmented } from "../../ui";
import { useRemembered } from "../../components/plot/useRemembered";
import styles from "./SweepView.module.css";

const NONE: ReadonlySet<string> = new Set();

interface Props {
  /** The sample's name, as the first field. */
  sample: ReactNode;
  values: Overrides;
  /** Keys the backend has something against. */
  refused: ReadonlySet<string>;
  onChange: (key: string, value: unknown) => void;
  reasons: readonly StartReason[];
  note: string | undefined;
  onStart: () => void;
  /** Values that are not as the strip started, and the way back. */
  changed: number;
  onReset: () => void;
  from?: "profile" | "test";
  /** Settings that a named test holds, which have no field then. */
  held?: ReadonlySet<string>;
  /** The key that keeps the values as a test. */
  keep?: ReactNode;
}

const LEADS = [
  { value: "2-wire", label: "2-wire" },
  { value: "4-wire", label: "4-wire" },
] as const;

const SOURCES = [
  { value: "voltage", label: "Voltage" },
  { value: "current", label: "Current" },
] as const;

/** The smallest number above zero: these have to be more than nothing. */
const ABOVE_ZERO = Number.EPSILON;

export function SweepStrip({ sample, values, refused, onChange, reasons, note, onStart, changed, onReset, from = "profile", held = NONE, keep }: Props) {
  const now = sweepValues(values);
  const [form, setForm] = useRemembered<{ moreOpen: boolean; held: Held }>("sweep-strip", { moreOpen: false, held: "step" });
  const [resetTo, setResetTo] = useState<SweepSource | null>(null);
  // The key alone goes from one form to the other. Two ends that happen to be
  // alike while they are typed must not become one field under the cursor.
  const [asOne, setAsOne] = useState(() => isSymmetric(now));
  const mirrored = asOne && isSymmetric(now);

  const edit = (change: RangeEdit) => {
    const held = "step" in change ? "step" : "points" in change ? "points" : form.held;
    if (held !== form.held) setForm({ held });
    setResetTo(null);
    for (const [key, value] of Object.entries(rangeEdit(now, change, held))) onChange(`sweep_${key}`, value);
  };
  const mirror = (on: boolean) => {
    setAsOne(on);
    if (on && !isSymmetric(now)) edit({ reach: reachOf(now) });
  };
  const setSource = (source: SweepSource) => {
    if (source === now.source) return;
    setAsOne(false);
    onChange("sweep_source", source);
    for (const [key, value] of Object.entries(SAFE_RANGE[source])) onChange(key, value);
    setResetTo(source);
  };
  const set = (key: string) => (value: unknown) => {
    setResetTo(null);
    onChange(key, value);
  };

  const unit = sourceUnit(now.source);
  const reach = reachOf(now);
  const delay = FIELD_META.SweepSettings?.sweep_delay;
  const nplc = FIELD_META.InstrumentSettings?.nplc;
  // Until the profile has been read there are no numbers yet.
  const known = (value: number): number | null => (Number.isFinite(value) ? value : null);
  const number = (key: string): number | null => (typeof values[key] === "number" ? values[key] : null);

  return (
    <SettingsStrip
      startLabel="Start sweep"
      reasons={reasons}
      note={note}
      onStart={onStart}
      moreOpen={form.moreOpen}
      onMore={() => setForm({ moreOpen: !form.moreOpen })}
      more={
        <>
          {held.has("sweep_source") ? null : <Segmented label="Source" options={SOURCES} value={now.source} onChange={setSource} />}
          <NumberField label="Step" unit={unit} zeroLike={reach} min={ABOVE_ZERO} value={known(now.step)} invalid={refused.has("sweep_step")} onChange={(step) => step !== null && edit({ step })} />
          {held.has("sweep_direction") ? null : <Segmented label="Direction" options={directions(now)} value={now.direction} onChange={set("sweep_direction")} />}
          <NumberField label="Delay before each reading" unit="s" min={delay?.min} max={delay?.max} value={number("sweep_delay")} invalid={refused.has("sweep_delay")} onChange={set("sweep_delay")} />
          <NumberField label="NPLC" min={nplc?.min} max={nplc?.max} digits={3} value={number("nplc")} invalid={refused.has("nplc")} onChange={set("nplc")} />
          {changed > 0 ? <Key onClick={onReset}>Back to the {from}</Key> : null}
          {keep}
          {resetTo === null ? null : (
            <p className={styles.reset} role="status">
              {resetTo === "current" ? "Now in amps: range, step and limit are reset to 0 to 1 mA, 50 µA, 2 V." : "Now in volts: range, step and limit are reset to 0 to 1 V, 50 mV, 100 mA."}
            </p>
          )}
        </>
      }
    >
      {sample}
      <Key disabled={known(reach) === null} aria-pressed={mirrored} aria-label="Same range below zero as above" onClick={() => mirror(!mirrored)}>
        ±
      </Key>
      {mirrored ? (
        <NumberField label="Sweep to ±" unit={unit} min={ABOVE_ZERO} value={known(now.stop)} invalid={refused.has("sweep_start") || refused.has("sweep_stop")} onChange={(to) => to !== null && edit({ reach: to })} />
      ) : (
        <>
          <NumberField label="From" unit={unit} zeroLike={reach} value={known(now.start)} invalid={refused.has("sweep_start")} onChange={(start) => start !== null && edit({ start })} />
          <NumberField label="To" unit={unit} zeroLike={reach} value={known(now.stop)} invalid={refused.has("sweep_stop")} onChange={(stop) => stop !== null && edit({ stop })} />
        </>
      )}
      <NumberField label={now.direction === "up_down" ? "Points/leg" : "Points"} integer figures={4} min={2} value={pointsOneWay(now)} invalid={refused.has("sweep_step")} onChange={(points) => points !== null && edit({ points })} />
      <NumberField label={now.source === "voltage" ? "Current limit" : "Voltage limit"} unit={limitUnit(now.source)} min={ABOVE_ZERO} value={number("sweep_compliance")} invalid={refused.has("sweep_compliance")} onChange={set("sweep_compliance")} />
      {held.has("sweep_measurement_type") ? null : (
        <Segmented label="Leads" options={LEADS} value={values.sweep_measurement_type === "4-wire" ? "4-wire" : "2-wire"} onChange={set("sweep_measurement_type")} />
      )}
    </SettingsStrip>
  );
}
