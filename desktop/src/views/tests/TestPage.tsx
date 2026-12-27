// A test, whole, one press away: what it fixes and why, what it leaves open,
// what is done by hand, and what it does not do. A fixed setting is changed
// here, and is then a departure.

import { useState, type ReactNode } from "react";
import { useApi } from "../../app/AppContext";
import type { Listed, TestRecord } from "../../generated/tests";
import { reasonText } from "../../lib/apiError";
import { MODE_LABEL } from "../../lib/fields";
import { specOf } from "../../lib/fieldOf";
import { entriesOf, labelIn } from "../../lib/namedTest";
import { settingValue } from "../../lib/settingWords";
import { readTests } from "../../state/tests";
import { setView, useUi } from "../../state/ui";
import { Dialog, Key, Reason } from "../../ui";
import { held, SettingField } from "../shared/SettingField";
import type { RunTest } from "../shared/runTest";
import type { Run } from "../shared/useRun";
import styles from "./tests.module.css";

interface Props {
  run: Run;
  test: RunTest;
  record: TestRecord | null;
  onClose: () => void;
}

export function TestPage({ run, test: { listed, definition }, record, onClose }: Props) {
  const { mode, does_not = [], procedure = [], further_reading = [] } = definition;
  return (
    <Dialog title={definition.title} width="wide" onClose={onClose}>
      <div className={styles.page}>
        <p className={styles.quiet}>
          {MODE_LABEL[mode]}, version {definition.version}
          {whose(listed) ? `, ${whose(listed)}` : ""}
          {definition.based_on ? `, from ${definition.based_on.replace(/_/g, " ")}` : ""}
        </p>
        <Part title="Fixed">
          {entriesOf(definition.fixed).map(([key, { value, reason }]) => (
            <Fixed key={key} run={run} name={key} value={value} reason={reason} departed={record !== null && key in record.departures} />
          ))}
        </Part>
        <Part title="Open">
          {entriesOf(definition.open).map(([key, { suggested, note }]) => (
            <li key={key}>
              <b>{labelIn(mode, key)}</b>
              <span>{suggested == null ? "from the profile" : settingValue(key, suggested)}</span>
              <span className={styles.quiet}>{note}</span>
            </li>
          ))}
        </Part>
        <Lines title="By hand" of={procedure} />
        <Lines title="What it does not do" of={does_not} />
        <Lines title="Further reading" of={further_reading} />
        {listed.scope === "built-in" ? null : <TakeOff listed={listed} />}
      </div>
    </Dialog>
  );
}

function Part({ title, children }: { title: string; children: ReactNode[] }) {
  if (children.length === 0) return null;
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      <ul className={styles.settings}>{children}</ul>
    </section>
  );
}

function Lines({ title, of }: { title: string; of: readonly string[] }) {
  if (of.length === 0) return null;
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      {of.map((line) => (
        <p key={line}>{line}</p>
      ))}
    </section>
  );
}

function Fixed({ run, name, value, reason, departed }: { run: Run; name: string; value: unknown; reason: string; departed: boolean }) {
  const { mode } = run.test!.definition;
  const [changing, setChanging] = useState(false);
  const open = changing || !held(run, name);
  return (
    <li data-departed={departed}>
      {open ? <SettingField mode={mode} name={name} settings={{ ...run, test: null, profile: null }} /> : <b>{labelIn(mode, name)}</b>}
      <span>{open ? `${settingValue(name, value)} in the test` : settingValue(name, value)}</span>
      <span className={styles.quiet}>{reason}</span>
      {run.locked ? null : open ? (
        <Key
          size="small"
          onClick={() => {
            run.onChange(name, value);
            setChanging(false);
          }}
        >
          Put back
        </Key>
      ) : hasField(run, name) ? (
        <Key size="small" aria-label={`Change ${labelIn(mode, name)}`} onClick={() => setChanging(true)}>
          Change
        </Key>
      ) : null}
    </li>
  );
}

/** The mode's screen has a field for it, and with these settings shows it. */
function hasField({ test, overrides }: Run, name: string): boolean {
  try {
    const { showWhen } = specOf(test!.definition.mode, name);
    return !showWhen || showWhen.in.includes(overrides[showWhen.key]);
  } catch {
    return false;
  }
}

/** "saved by Ada on 27 Dec, for everyone"; empty for a shipped test. */
export function whose({ scope, saved_by, saved_at }: Listed): string {
  if (scope === "built-in") return "";
  const on = saved_at ? ` on ${new Date(saved_at).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}` : "";
  return `saved by ${saved_by ?? "somebody"}${on}${scope === "shared" ? ", for everyone" : ""}`;
}

/** Taking a saved test off the list, in two presses. The files that name it
 *  keep what they name. */
export function TakeOff({ listed: { definition, scope } }: { listed: Listed }) {
  const api = useApi();
  const { username } = useUi();
  const [sure, setSure] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const takeOff = async () => {
    if (username === null) return;
    try {
      await api.withdrawTest(definition.id, username, scope === "shared");
      setView("tests");
      await readTests(api, username);
    } catch (reason) {
      setProblem(reasonText(reason));
    }
  };
  return (
    <div className={styles.takeOff}>
      {sure ? (
        <>
          <Reason>{scope === "shared" ? "Off everyone's list." : "Off the list."} Data files keep the version they name.</Reason>
          <Key onClick={() => void takeOff()}>Take off</Key>
          <Key onClick={() => setSure(false)}>Keep</Key>
        </>
      ) : (
        <Key size="small" aria-label={`Take ${definition.title} off the list`} onClick={() => setSure(true)}>
          Take off the list
        </Key>
      )}
      {problem ? <Reason>{problem}</Reason> : null}
    </div>
  );
}
