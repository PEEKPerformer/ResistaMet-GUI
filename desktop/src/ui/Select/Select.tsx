// One of many. The list is the system's own.

import { Well } from "../Field/Field";
import styles from "./Select.module.css";

export interface SelectProps {
  label: string;
  options: readonly { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
  /** How many characters it is wide. */
  figures?: number | undefined;
  disabled?: boolean | undefined;
}

export function Select({ label, options, value, onChange, figures = 14, disabled }: SelectProps) {
  return (
    <Well label={label} figures={figures}>
      <select className={styles.select} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <svg className={styles.mark} viewBox="0 0 10 6" aria-hidden="true">
        <path d="M1 1L5 5L9 1" />
      </svg>
    </Well>
  );
}
