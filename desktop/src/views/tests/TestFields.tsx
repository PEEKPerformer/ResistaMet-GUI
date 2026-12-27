// What a test has to be told, as fields in a row of their own. The definition says what
// each is, its bounds and its unit; the backend judges what is typed.

import type { Input } from "../../generated/tests";
import { entriesOf } from "../../lib/namedTest";
import { NumberField, TextField } from "../../ui";
import type { Issue } from "../../lib/api";
import type { RunTest } from "../shared/runTest";
import styles from "./tests.module.css";

export function TestFields({ test, issues, locked }: { test: RunTest; issues: readonly Issue[]; locked: boolean }) {
  const inputs = entriesOf(test.definition.inputs);
  if (inputs.length === 0) return null;
  const refused = new Set(issues.map(({ key }) => key));
  return (
    <fieldset className={styles.fields} aria-label="Entered for the test" disabled={locked}>
      {inputs.map(([name, input]) => (
        <InputField key={name} input={input} value={test.inputs[name]} invalid={refused.has(`test.${name}`)} onChange={(value) => test.onInput(name, value)} />
      ))}
    </fieldset>
  );
}

interface Props {
  input: Input;
  value: unknown;
  invalid?: boolean;
  onChange: (value: unknown) => void;
}

function InputField({ input: { label, kind = "number", unit, optional, at_least }, value, invalid = false, onChange }: Props) {
  if (kind === "text") {
    return <TextField label={label} figures={9} placeholder={optional ? "optional" : undefined} value={typeof value === "string" ? value : ""} invalid={invalid} onChange={(text) => onChange(text === "" ? null : text)} />;
  }
  return (
    <NumberField
      label={label}
      unit={unit || undefined}
      figures={kind === "whole number" ? 4 : 5}
      digits={3}
      nullable
      integer={kind === "whole number"}
      min={at_least ?? undefined}
      value={typeof value === "number" ? value : null}
      invalid={invalid}
      onChange={onChange}
    />
  );
}
