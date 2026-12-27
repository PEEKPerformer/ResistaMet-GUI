// A test before its run: what it is for, what its checks find, what a run
// would not keep of it, and the leads it wants.

import { useState } from "react";
import { Drawing } from "../../frame";
import type { CircuitReport } from "../../instrument/circuit/report";
import { Wiring } from "../../instrument/circuit/Wiring";
import type { Mode } from "../../generated/settings";
import type { TestRecord } from "../../generated/tests";
import { departureWords, entriesOf } from "../../lib/namedTest";
import { useUi } from "../../state/ui";
import { Key, Reason } from "../../ui";
import { KeepAsTest } from "./KeepAsTest";
import type { NamedRun } from "./TestParts";
import { TestPage } from "./TestPage";
import styles from "./tests.module.css";

export function TestReady({ run, test }: NamedRun) {
  const { definition } = test;
  const [open, setOpen] = useState(false);
  const record = (run.resolved?.settings.test as TestRecord | undefined) ?? null;
  const fixed = Object.keys(definition.fixed ?? {}).length;
  return (
    <section className={styles.ready} aria-label="Test">
      <header>
        <div>
          <h1>{definition.title}</h1>
          <p>{definition.purpose}</p>
        </div>
        <div className={styles.keys}>
          <Key aria-haspopup="dialog" onClick={() => setOpen(true)}>
            {fixed > 0 ? `Fixes ${fixed} ${fixed === 1 ? "setting" : "settings"}` : "About"}
          </Key>
          <KeepAsTest mode={definition.mode} run={run} />
        </div>
      </header>
      {record ? <Findings mode={definition.mode} record={record} onPutBack={() => entriesOf(definition.fixed).forEach(([key, { value }]) => key in record.departures && run.onChange(key, value))} /> : null}
      {open ? <TestPage run={run} test={test} record={record} onClose={() => setOpen(false)} /> : null}
    </section>
  );
}

/** What a run differs in from the test, and what the checks said, as it was
 *  or will be written in the file. `against`: only what speaks against it. */
export function Findings({ mode, record, against = false, onPutBack }: { mode: Mode; record: TestRecord; against?: boolean; onPutBack?: () => void }) {
  const departures = departureWords(mode, record.departures);
  const checks = entriesOf(record.prechecks).filter(([, { status }]) => !against || status !== "ok");
  if (departures.length === 0 && checks.length === 0) return null;
  return (
    <div className={styles.findings}>
      {departures.length > 0 ? (
        <div className={styles.departs}>
          <Reason>Departs from the test: {departures.join("; ")}</Reason>
          {onPutBack ? (
            <Key size="small" onClick={onPutBack}>
              Put back
            </Key>
          ) : null}
        </div>
      ) : null}
      {checks.map(([name, { status, message }]) =>
        status === "ok" ? <p key={name}>{sentence(message)}</p> : <Reason key={name}>{status === "skipped" ? `Not checked: ${message}` : sentence(message)}</Reason>,
      )}
    </div>
  );
}

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Modes measured through two ends. The others draw their own contacts. */
const LEADS: Partial<Record<Mode, string | null>> = { resistance: "res_measurement_type", sweep: "sweep_measurement_type", source_v: null, source_i: null };

const NOT_REPORTED: CircuitReport = { output: "off", wires: null, terminals: null, atLimit: false };

export function TestWiring({ run, test: { definition } }: NamedRun) {
  const { sampleName } = useUi();
  const key = LEADS[definition.mode];
  if (key === undefined) return null;
  const asked = key !== null && run.overrides[key] === "4-wire" ? 4 : 2;
  return (
    <div className={styles.wiring}>
      <h2>Leads, {asked}-wire</h2>
      <Drawing draw={(size) => <Wiring {...size} report={NOT_REPORTED} asked={asked} sample={sampleName.trim() || "sample"} quantity={null} />} />
    </div>
  );
}
