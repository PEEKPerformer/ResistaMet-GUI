// What stands under the display: the settings of the next run, or, while a
// run waits for a wiring, its answers.

import { useState } from "react";
import { SampleField, SettingsStrip } from "../../frame";
import { formatEngineering } from "../../lib/format";
import { KEEP, PROCEED, type VdpAsk } from "../../lib/vdpAsk";
import { setSampleName, useUi } from "../../state/ui";
import { Key } from "../../ui";
import { SettingField } from "../shared/SettingField";
import type { Run } from "../shared/useRun";
import { useStartReasons } from "../shared/useStartReasons";
import { KeepAsTest } from "../tests/KeepAsTest";
import { CableColours } from "./CableColours";
import { ThicknessField } from "./ThicknessField";
import { useEnter } from "./useEnter";
import styles from "./vdp.module.css";

/** `after`: the run just finished, once the next sample's name is there. */
export function SettingsOfNext({ run, after, note }: { run: Run; after: string | null; note: string | undefined }) {
  const { sampleName } = useUi();
  const [more, setMore] = useState(false);
  const reasons = useStartReasons(run.blockers());
  const { waiting } = run.commands;
  const field = { mode: "vdp" as const, settings: run };
  return (
    <SettingsStrip
      key={run.resets}
      reasons={waiting("start") ? [{ text: "Starting" }] : reasons}
      note={note}
      onStart={() => void run.start()}
      moreOpen={more}
      onMore={() => setMore(!more)}
      more={
        <>
          <SettingField {...field} name="vdp_settling_s" />
          <SettingField {...field} name="nplc" digits={2} figures={4} />
          <SettingField {...field} name="vdp_voltage_range_auto" />
          <CableColours />
          {run.changed > 0 ? <Key onClick={run.reset}>Reset to {run.test ? "the test" : "profile"}</Key> : null}
          {run.test ? null : <KeepAsTest mode="vdp" run={run} />}
        </>
      }
    >
      <SampleField value={sampleName} onChange={setSampleName} after={after} />
      <ThicknessField settings={run} />
      <SettingField {...field} name="vdp_current" />
      <SettingField {...field} name="vdp_voltage_compliance" digits={2} figures={4} />
      <SettingField {...field} name="vdp_readings_per_polarity" figures={3} />
    </SettingsStrip>
  );
}

export interface AnswersProps {
  ask: VdpAsk;
  /** Taking an answer, and for long enough on screen to have been read. */
  ready: boolean;
  open: boolean;
  /** The resistance the wiring has, to be kept. */
  reading: string | null;
  note: string;
  onAnswer: (choice: string) => void;
  onAbort: () => void;
}

export function Answers({ ask, ready, open, reading, note, onAnswer, onAbort }: AnswersProps) {
  const measure = () => {
    if (ready) onAnswer(PROCEED);
  };
  useEnter(measure);
  return (
    <section className={styles.answers} aria-label="Answers">
      <Key onClick={onAbort} disabled={!open}>
        Abort
      </Key>
      {ask.mayKeep ? (
        <Key onClick={() => onAnswer(KEEP)} disabled={!open}>
          Keep {ask.problem ? "it" : reading} and go on
        </Key>
      ) : null}
      <p className={styles.note}>{note}</p>
      <Key kind="primary" size="large" aria-disabled={!ready || undefined} aria-keyshortcuts="Enter" onClick={measure}>
        {reading === null ? "Measure" : "Measure again"}
        <kbd aria-hidden="true">Enter</kbd>
      </Key>
    </section>
  );
}

/** A limit as it is set: "5 V", "60 V". */
export const plainVolts = (volts: number): string => `${Number(volts.toPrecision(4))} V`;

/** "1.000 mA each way", "up to 5 V", "5 readings each". */
export function askedFor(measurement: Record<string, unknown> | null): string[] {
  if (measurement === null) return [];
  const { vdp_current: amps, vdp_voltage_compliance: limit, vdp_readings_per_polarity: count } = measurement;
  const said: string[] = [];
  if (typeof amps === "number") said.push(`${formatEngineering(amps, "A")} each way`);
  if (typeof limit === "number") said.push(`up to ${plainVolts(limit)}`);
  if (typeof count === "number") said.push(count === 1 ? "1 reading each" : `${count} readings each`);
  return said;
}
