// The self-test: one resistor, every range it reaches, both ways. Under it the
// instrument's log, which follows its serial number.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { KnownResistor, NextResistor, RangeResult, SelfTestPlan, SelfTestResult } from "../../generated/self_test";
import { reasonText } from "../../lib/apiError";
import { dayOf } from "../../lib/checkLog";
import { enteredAs, functionText, lineWords, nameFor, nextWords, noticesText, oneWayOnly, planWords, rangeText, readsText, resistorOf, sinceText, withOhms, type Resistor } from "../../lib/selfTest";
import { useRefused } from "../../state/refusedText";
import { setInstrumentRecord, setResistor, setSelfTest, useInstrumentRecord, useResistor, useSelfTest } from "../../state/selfTest";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { Key, LiveKey, Notice, NumberField, Reason, Switch, Table, TextField } from "../../ui";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

const SHOWN = 12;
/** So many of the resistors with a name can be picked. */
const PICKED = 6;

export function SelfTest() {
  const { instrument } = useSession();
  return (
    <Section title="Self-test and log" note="One ordinary resistor shows whether a range of the instrument reads wrong. It is no calibration.">
      {instrument === null ? <p>No instrument has answered yet.</p> : <Test key={instrument.idn} />}
      <Log />
    </Section>
  );
}

function usePlan({ ohms, watts, four }: Resistor): { plan: SelfTestPlan | null; problem: string | null } {
  const api = useApi();
  const [answer, setAnswer] = useState<{ plan: SelfTestPlan | null; problem: string | null }>({ plan: null, problem: null });
  useEffect(() => {
    if (ohms === null || watts === null) return setAnswer({ plan: null, problem: null });
    let current = true;
    api.selfTestPlan(ohms, watts, four).then(
      (plan) => current && setAnswer({ plan, problem: null }),
      (reason: unknown) => current && setAnswer({ plan: null, problem: reasonText(reason) }),
    );
    return () => void (current = false);
  }, [api, ohms, watts, four]);
  return answer;
}

function Test() {
  const api = useApi();
  const { status, instrument } = useSession();
  const { username } = useUi();
  const resistor = useResistor();
  const state = useSelfTest();
  const { plan, problem } = usePlan(resistor);
  const { busy, error, ask } = useAsk();
  const running = state?.running === true;
  const { ohms, watts, name, four } = resistor;
  const record = useInstrumentRecord();
  const known = record?.resistors ?? [];
  const suggested = ohms === null ? null : nameFor(ohms, known);
  // Text that a field would not take: the test would be for the number before it.
  const refused = useRefused("profile").length > 0;
  const reaches = plan?.ranges.some(({ tested }) => tested) ?? false;
  const start = () =>
    void ask("start", async () => {
      if (username !== null && ohms !== null && watts !== null) setSelfTest(await api.startSelfTest({ username, ohms, watts, resistor: name, four_leads: four }));
    });
  return (
    <Group title="Self-test">
      {known.length > 0 ? (
        <div className={styles.keys} role="group" aria-label="Resistors with a name">
          {known.slice(0, PICKED).map((one) => (
            <Key key={one.name} size="small" aria-pressed={one.name === name && one.ohms === ohms} disabled={running} onClick={() => setResistor(enteredAs(one))}>
              {one.name}
            </Key>
          ))}
        </div>
      ) : null}
      <div className={styles.line}>
        <NumberField label="Resistor" unit="Ω" value={ohms} min={10} max={1e6} digits={4} figures={7} disabled={running} onChange={(value) => setResistor(withOhms(resistor, value, known))} />
        <NumberField label="Power it bears" unit="W" ask={["W", "mW"]} value={watts} min={0.05} max={100} digits={3} figures={6} disabled={running} onChange={(value) => setResistor({ ...resistor, watts: value })} />
        <TextField label="Its name, to compare next time" figures={22} placeholder={suggested ?? ""} value={name} disabled={running} onChange={(value) => setResistor({ ...resistor, name: value.slice(0, 64) })} />
        {name === "" && suggested !== null && !running ? <Key onClick={() => setResistor({ ...resistor, name: suggested })}>Call it {suggested}</Key> : null}
      </div>
      {name !== "" && !known.some((one) => one.name === name) ? <p className={styles.quiet}>Write {name} on it and keep it: next time the app says whether anything has changed.</p> : null}
      <Switch label="All four leads are on it: try reading with four as well" checked={four} disabled={running} onChange={(on) => setResistor({ ...resistor, four: on })} />
      {problem ? <Reason>{problem}</Reason> : null}
      {ohms !== null && watts === null ? <p>Enter the power it bears: a small one of this value could burn. It is printed on it, or in its data sheet.</p> : null}
      {plan ? (
        <p>
          {planWords(plan).tests} {planWords(plan).not} {reaches ? planWords(plan).most : "One between 100 Ω and 100 kΩ does."}
        </p>
      ) : null}
      <p>
        {status?.practice
          ? "The simulated instrument has a resistor of 100 Ω on it."
          : `Put it between INPUT/OUTPUT HI and LO${four ? ", with 4-WIRE SENSE HI and LO on it as well," : ","} and no sample, at the terminals that are selected on the instrument.`}
      </p>
      <div className={styles.keys}>
        <LiveKey kind="primary" disabled={running || busy !== null || !reaches || refused || status?.state !== "idle"} onClick={start}>
          {running ? `Testing, ${state.done} of ${state.of || "…"}` : "Start the self-test"}
        </LiveKey>
        {running ? <p className={styles.quiet}>Stop is at the top, as always. Nothing is kept then.</p> : null}
      </div>
      {error ? <Reason>{error}</Reason> : null}
      {state?.problem ? (
        <Notice tone={state.problem.code === "output_runs_away" ? "alarm" : "attention"} title={state.problem.title}>
          <p>{state.problem.next_step}</p>
        </Notice>
      ) : null}
      {/* Of this instrument: another one may have been connected since. */}
      {state?.result && state.result.instrument === instrument?.idn ? <Result result={state.result} /> : null}
      {/* Once the record has this test in it: until then it would name what was just tested. */}
      {state?.result && state.result.instrument === instrument?.idn && !running && record?.next_resistor && record.lines.some(({ file }) => file !== "" && file === state.result!.file) ? <Next next={record.next_resistor} known={known} /> : null}
    </Group>
  );
}

/** Said once, under a result: one resistor is a whole test, and a second adds to it. */
function Next({ next, known }: { next: NextResistor; known: readonly KnownResistor[] }) {
  return (
    <div className={styles.keys}>
      <p className={styles.quiet}>{nextWords(next)}</p>
      <Key size="small" onClick={() => setResistor(resistorOf(next, known))}>
        Enter it
      </Key>
    </div>
  );
}

const way = (outcome: RangeResult["plus"]) => (outcome === "fail" ? <b className={styles.refused}>wrong</b> : outcome === "pass" ? "right" : "–");

function Result({ result }: { result: SelfTestResult }) {
  const tested = result.ranges.filter((range) => range.tested);
  const since = sinceText(result);
  return (
    <div className={styles.stack} role="region" aria-label="Result of the self-test">
      {result.verdict === "fail" ? (
        <Notice tone="attention" title={result.headline}>
          {oneWayOnly(tested) ? <p>To be sure, turn the resistor round and test again. If the same direction is wrong, it is the instrument.</p> : null}
          <p>Avoid what is wrong until it is repaired. What was measured with it before is in doubt.</p>
        </Notice>
      ) : (
        <p>
          <b>Passed.</b> {result.headline}
        </p>
      )}
      <p>
        {readsText(result)} {since?.why === null ? since.says : null}
      </p>
      {since?.why ? (
        <Notice tone="attention" title={since.says}>
          <p>{since.why}</p>
        </Notice>
      ) : null}
      {result.not_kept ? <Reason>It is not in the log: {result.not_kept}</Reason> : null}
      <Table
        label="By range"
        rows={[
          ...tested.map((range) => ({ ...range, what: rangeText(range), from: noticesText(range) })),
          ...result.functions.map((its) => ({ ...its, what: functionText(its), from: "" })),
        ]}
        rowKey={({ what }) => what}
        columns={[
          { id: "range", head: "Range", text: true, cell: ({ what }) => what },
          { id: "plus", head: "Positive", text: true, cell: ({ plus }) => way(plus) },
          { id: "minus", head: "Negative", text: true, cell: ({ minus }) => way(minus) },
          { id: "notices", head: "Shows errors from", cell: ({ from }) => from },
          { id: "said", head: "", text: true, long: true, cell: ({ said }) => said },
        ]}
      />
    </div>
  );
}

function Log() {
  const api = useApi();
  const record = useInstrumentRecord();
  const { username } = useUi();
  const [note, setNote] = useState("");
  const [all, setAll] = useState(false);
  const { busy, error, ask } = useAsk();
  if (record === null || username === null) return null;
  const lines = [...record.lines].reverse();
  const add = () =>
    void ask("note", async () => {
      setInstrumentRecord(await api.addInstrumentNote(username, note.trim()));
      setNote("");
    });
  return (
    <Group title={`Log of ${record.model.replace(/^MODEL /, "")}, serial ${record.serial}`}>
      <Table
        label="Log"
        rows={all ? lines : lines.slice(0, SHOWN)}
        rowKey={(line) => `${line.date}${line.test}${line.reason}`}
        empty="Nothing yet."
        columns={[
          { id: "date", head: "Date", text: true, cell: ({ date }) => dayOf(date) },
          { id: "what", head: "What", text: true, cell: (line) => lineWords(line).what },
          { id: "says", head: "", text: true, long: true, cell: (line) => lineWords(line).says },
          { id: "user", head: "By", text: true, cell: ({ user }) => user },
        ]}
      />
      {lines.length > SHOWN && !all ? (
        <Key size="small" onClick={() => setAll(true)}>
          All {lines.length}
        </Key>
      ) : null}
      <form
        className={styles.line}
        onSubmit={(e) => {
          e.preventDefault();
          if (note.trim()) add();
        }}
      >
        <TextField label="Add a note" figures={44} placeholder="Back from repair" value={note} onChange={(value) => setNote(value.slice(0, 500))} />
        <Key type="submit" disabled={busy !== null || note.trim() === ""}>
          Add
        </Key>
      </form>
      <Switch
        label="Remind a year after the last self-test or calibration"
        checked={!record.reminders_off}
        disabled={busy !== null}
        onChange={(on) => void ask("reminder", async () => setInstrumentRecord(await api.answerReminder(username, on ? "yearly" : "never")))}
      />
      {error ? <Reason>{error}</Reason> : null}
      <p className={styles.quiet}>It is in the data folder, goes by the serial number, and is the same for everybody there.</p>
    </Group>
  );
}
