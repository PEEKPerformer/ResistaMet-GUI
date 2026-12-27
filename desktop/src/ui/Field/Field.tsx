// A label over a control, and the two fields that need no more than text.

import { useId, type CSSProperties, type ReactNode, type Ref } from "react";
import styles from "./Field.module.css";

const wide = (figures: number) => ({ "--figures": figures }) as CSSProperties;

export interface TextFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string | undefined;
  /** How many characters it is wide. */
  figures?: number | undefined;
  invalid?: boolean | undefined;
  disabled?: boolean | undefined;
  inputRef?: Ref<HTMLInputElement> | undefined;
  /** What it holds is a suggestion: a click into it selects all of it. */
  suggested?: boolean | undefined;
}

export function TextField({ label, value, onChange, placeholder, figures = 16, invalid = false, disabled, inputRef, suggested = false }: TextFieldProps) {
  const id = useId();
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label}
      </label>
      <div className={styles.well} style={wide(figures)}>
        <input
          id={id}
          ref={inputRef}
          value={value}
          placeholder={placeholder}
          aria-invalid={invalid || undefined}
          disabled={disabled}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => onChange(e.target.value)}
          onMouseDown={(e) => {
            if (!suggested || document.activeElement === e.currentTarget) return;
            e.preventDefault();
            e.currentTarget.focus();
            e.currentTarget.select();
          }}
        />
      </div>
    </div>
  );
}

/** A label around a control that draws its own well's contents. */
export function Well({ label, figures, children }: { label: string; figures: number; children: ReactNode }) {
  return (
    <label className={styles.field}>
      <span className={styles.label}>{label}</span>
      <span className={styles.well} style={wide(figures)}>
        {children}
      </span>
    </label>
  );
}

/** A value the test sets, where a manual run would have a field. */
export function FixedField({ label, value }: { label: string; value: string }) {
  return (
    <div className={styles.field}>
      <span className={styles.label}>{label}, fixed</span>
      <span className={styles.fixed}>{value}</span>
    </div>
  );
}
