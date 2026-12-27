// The sample's name. After a run it holds the suggested next one, selected:
// typing replaces it and Enter starts.

import { useEffect, useRef } from "react";
import { TextField } from "../../ui";

export interface SampleFieldProps {
  value: string;
  onChange: (value: string) => void;
  /** Set once a run is done, to its id: the field takes focus once for each. */
  after?: string | null | undefined;
  invalid?: boolean | undefined;
}

export function SampleField({ value, onChange, after = null, invalid }: SampleFieldProps) {
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (after === null) return;
    input.current?.focus({ preventScroll: true });
    input.current?.select();
  }, [after]);
  return (
    <TextField
      label={after === null ? "Sample" : "Next sample"}
      placeholder="name"
      value={value}
      onChange={onChange}
      invalid={invalid}
      inputRef={input}
    />
  );
}
