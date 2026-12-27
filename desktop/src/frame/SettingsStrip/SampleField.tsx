// The sample's name. After a run it holds the suggested next one: a click into
// it selects the name, and typing replaces it. It never takes the focus
// itself, since Enter in it starts a run.

import { TextField } from "../../ui";

export interface SampleFieldProps {
  value: string;
  onChange: (value: string) => void;
  /** The sample that the name follows; null for one that was typed. */
  after?: string | null | undefined;
}

export function SampleField({ value, onChange, after = null }: SampleFieldProps) {
  return <TextField label={after === null ? "Sample" : "Next sample"} placeholder="name" value={value} onChange={onChange} suggested={after !== null} />;
}
