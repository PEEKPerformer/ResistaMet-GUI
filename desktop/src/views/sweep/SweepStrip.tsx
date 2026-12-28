// The settings of the next sweep. Its range is one thing said in one of two
// ways, "from ... to ..." or "± ...", and its step and its number of points
// are two ways to say the other: typing either sets both.

import { useState, type ReactNode } from "react";
import { SettingsStrip, type StartReason } from "../../frame";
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
import { Key, NumberField, Segmented } from "../../ui";
import { useRemembered } from "../../components/plot/useRemembered";
import { Group, More, WayBack } from "../shared/More";
import { held, Marked, refuses, SettingField, type Settings } from "../shared/SettingField";
import type { Run } from "../shared/useRun";
import styles from "./SweepView.module.css";

interface Props {
  /** The sample's name, as the first field. */
  sample: ReactNode;
  /** Where the leads are, after how many there are. */
  terminals?: ReactNode;
  run: Settings & Pick<Run, "again" | "changed" | "reset" | "test">;
  reasons: readonly StartReason[];
  note: string | undefined;
  onStart: () => void;
  /** The key that keeps the values as a test. */
  keep?: ReactNode;
}

/** The smallest number above zero: these have to be more than nothing. */
const ABOVE_ZERO = Number.EPSILON;

export function SweepStrip({ sample, terminals, run, reasons, note, onStart, keep }: Props) {
  const values = run.overrides;
  const now = sweepValues(values);
  const [form, setForm] = useRemembered<{ moreOpen: boolean; held: Held }>("sweep-strip", { moreOpen: false, held: "step" });
  const [resetTo, setResetTo] = useState<SweepSource | null>(null);
  // The key alone goes from one form to the other. Two ends that happen to be
  // alike while they are typed must not become one field under the cursor.
  const [asOne, setAsOne] = useState(() => isSymmetric(now));
  const rangeHeld = held(run, "sweep_start") || held(run, "sweep_stop");
  const mirrored = !rangeHeld && asOne && isSymmetric(now);

  const edit = (change: RangeEdit) => {
    const keeps = "step" in change || held(run, "sweep_step") ? "step" : "points" in change ? "points" : form.held;
    if (keeps !== form.held) setForm({ held: keeps });
    setResetTo(null);
    for (const [key, value] of Object.entries(rangeEdit(now, change, keeps))) run.onChange(`sweep_${key}`, value);
  };
  const mirror = (on: boolean) => {
    setAsOne(on);
    if (on && !isSymmetric(now)) edit({ reach: reachOf(now) });
  };
  const setSource = (source: SweepSource) => {
    if (source === now.source) return;
    setAsOne(false);
    run.onChange("sweep_source", source);
    for (const [key, value] of Object.entries(SAFE_RANGE[source])) run.onChange(key, value);
    setResetTo(source);
  };
  const set = (key: string, value: unknown) => {
    setResetTo(null);
    run.onChange(key, value);
  };
  const settings = { ...run, onChange: set };
  const field = (name: string, figures?: number, digits?: number) => <SettingField mode="sweep" name={name} settings={settings} figures={figures} digits={digits} />;
  /** A field that is more than its setting: it speaks in the source's unit. */
  const own = (name: string, control: ReactNode) => (held(run, name) ? null : <Marked settings={run} name={name}>{control}</Marked>);

  const unit = sourceUnit(now.source);
  const reach = reachOf(now);
  // Until the profile has been read there are no numbers yet.
  const known = (value: number): number | null => (Number.isFinite(value) ? value : null);
  const limit = values.sweep_compliance;

  return (
    <SettingsStrip
      startLabel="Start sweep"
      reasons={reasons}
      note={note}
      onStart={onStart}
      enter={run.again}
      moreOpen={form.moreOpen}
      onMore={() => setForm({ moreOpen: !form.moreOpen })}
      more={
        <More>
          <Group title="Sweep">
            <SettingField mode="sweep" name="sweep_source" settings={{ ...run, onChange: (_, source) => setSource(source as SweepSource) }} />
            {own("sweep_step", <NumberField label="Step" unit={unit} zeroLike={reach} min={ABOVE_ZERO} value={known(now.step)} invalid={refuses(run, "sweep_step")} onChange={(step) => step !== null && edit({ step })} />)}
            {own("sweep_direction", <Segmented label="Direction" options={directions(now)} value={now.direction} onChange={(direction) => set("sweep_direction", direction)} />)}
            {field("sweep_delay", 5)}
          </Group>
          <Group title="Reading">
            {field("nplc", 5, 3)}
            {field("auto_zero")}
          </Group>
          <Group title="Averaging">
            {field("filter_enabled")}
            {field("filter_type")}
            {field("filter_count", 4)}
          </Group>
          <WayBack run={run} />
          {keep}
          {resetTo === null ? null : (
            <p className={styles.reset} role="status">
              {resetTo === "current" ? "Now in amps: range, step and limit are reset to 0 to 1 mA, 50 µA, 2 V." : "Now in volts: range, step and limit are reset to 0 to 1 V, 50 mV, 100 mA."}
            </p>
          )}
        </More>
      }
    >
      {sample}
      {rangeHeld ? null : (
        <Key disabled={known(reach) === null} aria-pressed={mirrored} aria-label="Same range below zero as above" onClick={() => mirror(!mirrored)}>
          ±
        </Key>
      )}
      {mirrored ? (
        <Marked settings={run} name={["sweep_start", "sweep_stop"]}>
          <NumberField label="Sweep to ±" unit={unit} min={ABOVE_ZERO} value={known(now.stop)} invalid={refuses(run, "sweep_start") || refuses(run, "sweep_stop")} onChange={(to) => to !== null && edit({ reach: to })} />
        </Marked>
      ) : (
        <>
          {own("sweep_start", <NumberField label="From" unit={unit} zeroLike={reach} value={known(now.start)} invalid={refuses(run, "sweep_start")} onChange={(start) => start !== null && edit({ start })} />)}
          {own("sweep_stop", <NumberField label="To" unit={unit} zeroLike={reach} value={known(now.stop)} invalid={refuses(run, "sweep_stop")} onChange={(stop) => stop !== null && edit({ stop })} />)}
        </>
      )}
      {held(run, "sweep_step") ? null : <NumberField label={now.direction === "up_down" ? "Points/leg" : "Points"} integer figures={4} min={2} value={pointsOneWay(now)} invalid={refuses(run, "sweep_step")} onChange={(points) => points !== null && edit({ points })} />}
      {own("sweep_compliance", <NumberField label={now.source === "voltage" ? "Current limit" : "Voltage limit"} unit={limitUnit(now.source)} min={ABOVE_ZERO} value={typeof limit === "number" ? limit : null} invalid={refuses(run, "sweep_compliance")} onChange={(value) => set("sweep_compliance", value)} />)}
      {field("sweep_measurement_type")}
      {terminals}
    </SettingsStrip>
  );
}
