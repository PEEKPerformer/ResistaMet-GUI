// What stands under the display: the settings of the next run, or, while a
// run waits for a wiring, its answers.

import { useState } from "react";
import { SampleField, SettingsStrip } from "../../frame";
import { formatEngineering } from "../../lib/format";
import { KEEP, PROCEED, type VdpAsk } from "../../lib/vdpAsk";
import { setSampleName, useUi } from "../../state/ui";
import { Key, LiveKey } from "../../ui";
import { WayBack } from "../shared/More";
import { SettingField } from "../shared/SettingField";
import { TerminalsSwitch } from "../shared/TerminalsSwitch";
import type { Run } from "../shared/useRun";
import { useStartReasons } from "../shared/useStartReasons";
import { KeepAsTest } from "../tests/KeepAsTest";
import { CableColours } from "./CableColours";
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
      heed={run.resolved?.self_test_found}
      onStart={() => void run.start()}
      enter={run.again}
      moreOpen={more}
      onMore={() => setMore(!more)}
      more={
        <>
          <SettingField {...field} name="vdp_settling_s" />
          <SettingField {...field} name="nplc" digits={2} figures={4} />
          <SettingField {...field} name="vdp_voltage_range_auto" />
          <CableColours />
          <WayBack run={run} />
          {run.test ? null : <KeepAsTest mode="vdp" run={run} />}
        </>
      }
    >
      <SampleField value={sampleName} onChange={setSampleName} after={after} />
      <SettingField {...field} name="vdp_thickness_cm" />
      <SettingField {...field} name="vdp_current" />
      <SettingField {...field} name="vdp_voltage_compliance" digits={2} figures={4} />
      <SettingField {...field} name="vdp_readings_per_polarity" figures={3} />
      <TerminalsSwitch run={run} />
    </SettingsStrip>
  );
}

export interface AnswersProps {
  ask: VdpAsk;
  /** It still takes an answer. */
  open: boolean;
  /** The resistance the wiring has, to be kept. */
  reading: string | null;
  note: string;
  onAnswer: (choice: string) => void;
  onAbort: () => void;
}

export function Answers({ ask, open, reading, note, onAnswer, onAbort }: AnswersProps) {
  return (
    <section className={styles.answers} aria-label="Answers">
      <Key onClick={onAbort} disabled={!open}>
        Abort
      </Key>
      {ask.mayKeep ? (
        <LiveKey off={!open} about={ask.promptId} onClick={() => open && onAnswer(KEEP)}>
          Keep {ask.problem ? "it" : reading} and go on
        </LiveKey>
      ) : null}
      <p className={styles.note}>{note}</p>
      <LiveKey kind="primary" size="large" off={!open} about={ask.promptId} enter onClick={() => open && onAnswer(PROCEED)}>
        {reading === null ? "Measure" : "Measure again"}
      </LiveKey>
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
