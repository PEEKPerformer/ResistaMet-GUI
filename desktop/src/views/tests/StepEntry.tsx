// The next step of a quantity set by hand, for a gloved hand: a wide field and
// a wide key that says what it writes. The field is empty again after each, so
// that a second press writes nothing. What has been entered is shown as the
// file has it, from the rows that carry it.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useApi } from "../../app/AppContext";
import { useShell } from "../../app/shell";
import type { HandStep } from "../../generated/tests";
import { parseEngineering } from "../../lib/engineeringParse";
import { formatElapsed } from "../../lib/format";
import { getSeries, useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { Key } from "../../ui";
import styles from "./tests.module.css";

export function StepEntry({ step: { quantity, unit = "" } }: { step: HandStep }) {
  const api = useApi();
  const { commands } = useShell();
  const { status } = useSession();
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const read = useReadableSample();
  const measuring = status?.state === "running" && read !== null;
  const entered = getSeries().marks.filter(({ label }) => label.startsWith(`${quantity} = `));
  useEffect(() => {
    if (measuring) input.current?.focus({ preventScroll: true });
  }, [measuring]);

  const value = parseEngineering(text.trim(), { unit, prefixes: false });
  const bad = text.trim() !== "" && value === null;
  const off = !measuring || value === null || commands.waiting("mark");
  const enter = (e: FormEvent) => {
    e.preventDefault();
    if (off) return;
    // What was typed goes once it is taken: a refused one is still there.
    void commands.send("mark", () => api.markStep(value).then(() => setText("")));
    input.current?.focus({ preventScroll: true });
  };
  return (
    <form className={styles.step} aria-label={`Next ${quantity} step`} autoComplete="off" onSubmit={enter}>
      <label>
        <span>Next {quantity} step</span>
        <span className={styles.stepWell}>
          <input ref={input} inputMode="decimal" value={text} disabled={!measuring} aria-invalid={bad || undefined} onChange={(e) => setText(e.target.value)} />
          {unit ? <span>{unit}</span> : null}
        </span>
      </label>
      <Key type="submit" kind="primary" size="large" aria-disabled={off || undefined}>
        {value === null ? "Record" : `Record ${quantity} = ${value} ${unit}`.trim()}
      </Key>
      <ol aria-label={`Steps entered: ${entered.length}`}>
        {entered.slice(-6).map(({ t, label }) => (
          <li key={t}>
            <b>{label.slice(quantity.length + 3)}</b> <small>{formatElapsed(t)}</small>
          </li>
        ))}
      </ol>
    </form>
  );
}
