// The next step of a quantity set by hand, for a gloved hand: a wide field and
// a wide key that says what it writes. The field is empty again at once, so that
// a second press writes nothing and the next can be typed. What has been entered
// is shown once a row carries it.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useApi } from "../../app/AppContext";
import { useShell } from "../../app/shell";
import type { HandStep } from "../../generated/tests";
import { parseEngineering } from "../../lib/engineeringParse";
import { sendText } from "../../lib/sendText";
import { useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { focusIsNowhere, Key } from "../../ui";
import { Steps } from "./Steps";
import { useTestResult } from "./TestResult";
import styles from "./tests.module.css";

export function StepEntry({ step: { quantity, unit = "" } }: { step: HandStep }) {
  const api = useApi();
  const { commands } = useShell();
  const { status } = useSession();
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const read = useReadableSample();
  const measuring = status?.state === "running" && read !== null;
  const steps = useTestResult()?.steps ?? [];
  useEffect(() => {
    if (measuring && focusIsNowhere()) input.current?.focus({ preventScroll: true });
  }, [measuring]);

  const value = parseEngineering(text.trim(), { unit, prefixes: false });
  const bad = text.trim() !== "" && value === null;
  const off = !measuring || value === null || commands.waiting("mark");
  const enter = (e: FormEvent) => {
    e.preventDefault();
    if (off) return;
    void commands.send("mark", () => sendText(text, setText, () => api.markStep(value)));
    input.current?.focus({ preventScroll: true });
  };
  const withdraw = (step: number) => {
    void commands.send("mark", () => api.withdrawStep(step));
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
      <Steps steps={steps} unit={unit} onWithdraw={measuring ? withdraw : undefined} />
    </form>
  );
}
