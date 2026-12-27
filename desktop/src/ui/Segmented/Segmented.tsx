// One of a few, all of them in sight. Radio buttons underneath: the arrow
// keys move between them and Tab passes them as one.

import { useId } from "react";
import field from "../Field/Field.module.css";
import styles from "./Segmented.module.css";

export interface SegmentedProps<T extends string | number> {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  /** "field" stands among fields with its label over it; "quiet" is for a
   *  plot's own controls and keeps the label for screen readers; "lines" is
   *  that for whole sentences, one under the other and never cut. */
  look?: "field" | "quiet" | "lines" | undefined;
  disabled?: boolean | undefined;
}

export function Segmented<T extends string | number>({ label, options, value, onChange, look = "field", disabled }: SegmentedProps<T>) {
  const name = useId();
  return (
    <div className={field.field} role="radiogroup" aria-label={label}>
      {look === "field" ? (
        <span className={field.label} aria-hidden="true">
          {label}
        </span>
      ) : null}
      <div className={styles.track} data-look={look}>
        {options.map((option) => (
          <label key={option.value} className={styles.option}>
            <input
              type="radio"
              name={name}
              checked={option.value === value}
              disabled={disabled}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </div>
  );
}
