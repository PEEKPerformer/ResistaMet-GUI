// The I-V sweep: the wait for it, and how each kind of result reads. The
// samples are made up, what is said of them is the backend's
// (make_results.py).

import { useState, type ComponentType } from "react";
import { SweepPlot } from "../../src/components/plot/SweepPlot";
import { AskedStrip, Drawing, SampleField, TodaysSamples, type Output, type TodaysSample } from "../../src/frame";
import type { SweepResultPayload } from "../../src/generated/events";
import type { Ghost } from "../../src/instrument/plane/ivFigure";
import type { Leg } from "../../src/instrument/plane/ivGeometry";
import type { Ask } from "../../src/instrument/plane/operating";
import { shownBehind } from "../../src/lib/sweep/compare";
import { askedWords, endWords, sweepFinding } from "../../src/lib/sweep/words";
import type { ResultFileActions } from "../../src/views/shared/useResultFile";
import { SweepResult } from "../../src/views/sweep/SweepResult";
import { SweepRunning } from "../../src/views/sweep/SweepRunning";
import { SweepStrip } from "../../src/views/sweep/SweepStrip";
import { plane } from "../drawings";
import { Screen } from "../Screen";
import results from "./results.json";

interface Case {
  ask: Ask;
  legs: Leg[];
  result: SweepResultPayload;
}
const CASES = results as unknown as Record<string, Case>;

const nothing = () => undefined;
const OFF: Output = { state: "off", readBack: "14:36:04" };
const ON: Output = { state: "on", volts: null, limit: "6 mA" };
const NAME = "1798350987_contact_B2_DATA_sweep_-1.0to1.0.csv";
const FILE: ResultFileActions = { name: NAME, folder: "measurement_data/Ana", onOpenFolder: nothing, copied: false, copy: nothing, problem: null };

const TODAY: readonly TodaysSample[] = [
  { id: "b1", name: "contact B1", time: "14:27", value: 211.84, u: 0.04 },
  { id: "a4", name: "contact A4", time: "14:21", value: 224.12, u: 0.05, note: "12 at the limit" },
  { id: "a3", name: "contact A3", time: "14:14", value: null, note: "no result" },
  { id: "a2", name: "contact A2", time: "14:02", value: 236.4, u: 0.4 },
  { id: "a1", name: "contact A1", time: "13:58", value: 209.93, u: 0.04 },
];

/** The well-behaved sample, letting `share` of the current through. */
const like = (share: number): Leg[] => CASES.ohmic!.legs.map((leg) => ({ ...leg, currents: leg.currents.map((i) => i * share) }));
const EARLIER: Record<string, Leg[]> = { b1: like(1.006), a4: like(0.951), a2: like(0.902), a1: like(1.015) };

function Pane({ current, compared }: { current?: TodaysSample; compared?: { chosen: Record<string, boolean>; onToggle: (id: string) => void } }) {
  const samples = current ? [current, ...TODAY] : TODAY;
  const shown = new Set(shownBehind(samples.map(({ id }) => id), current?.id, compared?.chosen ?? {}));
  return <TodaysSamples title="Sweeps" unit="Ω" quantity="r" samples={samples} current={current?.id} onOpen={nothing} compare={compared && { shown, onToggle: compared.onToggle }} />;
}

function Strip({ after, sample: first, reasons = [] }: { after?: string; sample: string; reasons?: { text: string }[] }) {
  const [sample, setSample] = useState(first);
  const [values, setValues] = useState<Record<string, unknown>>({
    sweep_source: "voltage", sweep_start: -1, sweep_stop: 1, sweep_step: 0.05, sweep_compliance: 6e-3, sweep_delay: 0.01, sweep_direction: "up_down", sweep_measurement_type: "4-wire", nplc: 1, auto_zero: "on", filter_enabled: true, filter_type: "repeat", filter_count: 10,
  });
  return (
    <SweepStrip
      sample={<SampleField value={sample} onChange={setSample} after={after} />}
      run={{ overrides: values, profile: null, resolved: null, test: null, onChange: (key, value) => setValues((now) => ({ ...now, [key]: value })), changed: 2, reset: nothing }}
      reasons={reasons}
      note="50 mV steps, ≈ 9 s."
      onStart={nothing}
    />
  );
}

function Ready() {
  return (
    <Screen output={OFF} mode="sweep" facts={[{ label: "Showing", value: "I-V sweep" }]} pane={<Pane />} strip={<Strip sample="contact B2" />}>
      <Drawing draw={plane("ready-sweep")} />
    </Screen>
  );
}

const SETTINGS = { sweep_measurement_type: "4-wire", sweep_delay: 0.01, nplc: 1 };

/** `back`: the first leg is in, the second under way. */
function Going({ back }: { back: boolean }) {
  const { ask, legs } = CASES.contact!;
  const startedAt = 1_798_350_000;
  const clock = { startedAt, backAt: back ? startedAt + 9 : null, durationS: 18 };
  return (
    <Screen
      output={ON}
      mode="sweep"
      facts={[{ label: "I-V sweep", value: "contact B2" }, { label: "Operator", value: "Ana", minor: true }, { label: "Elapsed", value: back ? "0:12" : "0:04" }]}
      pane={<Pane compared={{ chosen: {}, onToggle: nothing }} />}
      strip={<AskedStrip asked={askedWords(SETTINGS, ask, { points: 41, legs: 2 })} file={NAME} />}
    >
      <SweepRunning clock={clock} now={(startedAt + (back ? 12 : 4)) * 1000} legs={2} done={back ? 1 : 0}>
        <SweepPlot ask={ask} reported={{ limit: back }} legs={back ? legs.slice(0, 1) : []} live={false} fits={[]} ghosts={ghosts(["b1", "a4"])} about={ABOUT} />
      </SweepRunning>
    </Screen>
  );
}

const ABOUT = { sample: "contact B2", mode: "I-V sweep", operator: "Ana", startedAt: new Date(2026, 11, 27, 14, 35, 50), note: "" };
const ghosts = (ids: string[]): Ghost[] => ids.flatMap((id) => (EARLIER[id] ? [{ name: TODAY.find((s) => s.id === id)!.name, legs: EARLIER[id]! }] : []));

function Result({ name }: { name: string }) {
  const { ask, legs, result } = CASES[name]!;
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const finding = sweepFinding(result, legs, ask);
  const [first] = finding.readings;
  const current: TodaysSample = { id: "b2", name: "contact B2", time: "14:36", value: finding.readings.length === 1 ? (first?.reading.value ?? null) : null, u: first?.reading.u, note: finding.readings.length === 1 && first?.reading.value !== null ? undefined : "no result" };
  const behind = shownBehind(["b2", ...TODAY.map(({ id }) => id)], "b2", chosen);
  // Only sweeps of the same kind lie beside one another.
  const comparable = ask.source === "voltage" && ask.limit === CASES.ohmic!.ask.limit;
  return (
    <Screen
      output={OFF}
      mode="sweep"
      facts={[{ label: "I-V sweep", value: "contact B2" }, { label: "Operator", value: "Ana", minor: true }]}
      pane={<Pane current={current} compared={{ chosen, onToggle: (id) => setChosen((now) => ({ ...now, [id]: !behind.includes(id) })) }} />}
      strip={<Strip sample="contact B3" after="run-12" />}
    >
      <SweepResult finding={finding} sample="contact B2" file={FILE} end={endWords({ reason: "completed", durationS: 9.4, samples: legs.reduce((n, leg) => n + leg.voltages.length, 0) })}>
        <SweepPlot ask={ask} reported={{ limit: true }} legs={legs} live={false} fits={finding.fits} ghosts={comparable ? ghosts(behind) : []} about={ABOUT} />
      </SweepResult>
    </Screen>
  );
}

export const SWEEP_SCENES: Record<string, ComponentType> = {
  "sweep-ready": Ready,
  "sweep-out": () => <Going back={false} />,
  "sweep-back": () => <Going back />,
  ...Object.fromEntries(Object.keys(CASES).map((name) => [`sweep-${name}`, () => <Result name={name} />])),
};
