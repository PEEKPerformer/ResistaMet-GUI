// Text that counts once it is finished: on leaving the field or Enter. Escape
// puts back what was there.

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { TextField, type TextFieldProps } from "../../ui";
import styles from "./forms.module.css";

export function CommitField({ value, onChange, ...field }: TextFieldProps) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  // Escape leaves the field, and leaving runs before the next render.
  const latest = useRef(text);
  const type = (next: string) => {
    latest.current = next;
    setText(next);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!(e.target instanceof HTMLInputElement)) return;
    if (e.key === "Enter") e.target.blur();
    if (e.key === "Escape") {
      if (latest.current !== value) e.stopPropagation();
      type(value);
      e.target.blur();
    }
  };
  const commit = () => {
    const next = latest.current.trim();
    type(next);
    if (next !== value) onChange(next);
  };
  return (
    <div className={styles.commit} onKeyDown={onKeyDown} onBlur={commit}>
      <TextField {...field} value={text} onChange={type} />
    </div>
  );
}
