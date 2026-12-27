// The sample's name. After a run it holds the suggested next one: a click into
// it selects the name, and typing replaces it. It never takes the focus
// itself, since Enter in it starts a run.

import { useState } from "react";
import { TextField } from "../../ui";

export interface SampleFieldProps {
  value: string;
  onChange: (value: string) => void;
  /** The finished run that the name follows; null when it follows none. */
  after?: string | null | undefined;
}

export function SampleField({ value, onChange, after = null }: SampleFieldProps) {
  // Once typed in, it is the person's own.
  const [typedAfter, setTypedAfter] = useState<string | null>(null);
  const change = (name: string) => {
    setTypedAfter(after);
    onChange(name);
  };
  return <TextField label={after === null ? "Sample" : "Next sample"} placeholder="name" value={value} onChange={change} suggested={after !== null && after !== typedAfter} />;
}
