// A labelled number in engineering notation: "1.000 mA", typed as 1, 1m, 1 mA
// or 1e-3.
//
// It is edited in the unit it shows and commits on blur or Enter. The value in
// and out is always in the base unit the backend uses, so nothing upstream has
// to know how it was displayed. What typed text means, and when it is refused,
// is lib/numberEdit.ts.

import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { cancelled, describeValue, entered, followed, idle, left, typed, type Edit, type NumberField as Grammar } from "../../lib/numberEdit";
import { setRefused, type RefusalScope } from "../../state/refusedText";
import { Well } from "./Field";
import styles from "./NumberField.module.css";

/** What the fields inside are for: text refused in Settings stops the change
 *  from being stored, anywhere else it stops Start. */
export const RefusalScopeContext = createContext<RefusalScope>("run");

export interface NumberFieldProps extends Grammar {
  /** What the screen calls the field, also in the list of what is in the way. */
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  disabled?: boolean;
  invalid?: boolean;
  placeholder?: string | undefined;
  /** How many figures it is wide. */
  figures?: number | undefined;
}

export function NumberField({ label, value, onChange, disabled = false, invalid = false, placeholder, figures = 5, ...field }: NumberFieldProps) {
  const [edit, setEdit] = useState<Edit>(() => idle(value, field));
  // Escape drops the edit and then leaves the field, and leaving runs before
  // the next render: handlers read the edit here, not from the render.
  const latest = useRef(edit);
  const update = (next: Edit) => {
    latest.current = next;
    setEdit(next);
  };
  const errorId = useId();

  const { unit, zeroLike } = field;
  useEffect(() => {
    // A field that is switched off has no use for text that was refused.
    update((disabled ? cancelled : followed)(latest.current, value, field));
    // `field` is a fresh object every render; these are what the text depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, unit, zeroLike, disabled]);

  const { refused } = edit;
  const scope = useContext(RefusalScopeContext);
  useEffect(() => {
    if (refused === null) return;
    setRefused(errorId, { scope, label, reason: refused });
    return () => setRefused(errorId, null);
  }, [errorId, scope, label, refused]);

  // Entering the field selects its text, so that typing replaces the number
  // instead of adding digits to it: 2 typed into "1" is 2, not 12. The text
  // changes on the way in, so the browser's own selection would be lost. The
  // same when a value reaches a field that is open and not typed in yet: 5 on
  // a 1 that has just appeared would be 15.
  const input = useRef<HTMLInputElement>(null);
  const { open, pristine } = edit;
  useLayoutEffect(() => {
    if (open) input.current?.select();
  }, [open, pristine]);

  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.currentTarget.blur();
    } else if (e.key === "Escape") {
      // With an edit to drop, Escape means that and no more: a dialog around
      // the field stays open.
      if (latest.current.text !== latest.current.pristine) e.stopPropagation();
      update(cancelled(latest.current, value, field));
      e.currentTarget.blur();
    }
  };

  const showRefusal = refused !== null && !open;
  return (
    <Well label={label} figures={open ? figures : Math.max(figures, edit.text.length)}>
      <input
        ref={input}
        className={styles.number}
        value={edit.text}
        disabled={disabled}
        aria-invalid={invalid || showRefusal || undefined}
        aria-describedby={showRefusal ? errorId : undefined}
        placeholder={placeholder}
        inputMode="decimal"
        spellCheck={false}
        onMouseDown={(e) => {
          // A first click enters the same way; the next one, in the field
          // already, puts the cursor where it lands.
          if (document.activeElement === e.currentTarget) return;
          e.preventDefault();
          e.currentTarget.focus();
        }}
        onFocus={() => update(entered(latest.current, value))}
        onChange={(e) => update(typed(latest.current, e.target.value))}
        onBlur={(e) => {
          // The window lost the keyboard, not the field: the half-typed
          // number is not finished.
          if (document.activeElement === e.currentTarget) return;
          const { edit: next, commit } = left(latest.current, value, field);
          update(next);
          if (commit !== undefined) onChange(commit);
        }}
        onKeyDown={onKey}
      />
      {unit !== undefined && edit.unit ? <span className={styles.unit}>{edit.unit}</span> : null}
      {showRefusal ? (
        <span className={styles.refusal} id={errorId}>
          {refused} — still {describeValue(value, field, edit.counted)}
        </span>
      ) : null}
    </Well>
  );
}
