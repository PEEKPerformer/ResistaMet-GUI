// A numeric field that speaks engineering notation.
//
// Shows "100.0 µA" at rest and is edited in the unit it shows; it commits on
// blur or Enter. The value in and out is always the base unit the backend
// uses, so nothing upstream has to know how it was displayed. What typed text
// means, and when it is refused, is lib/numberEdit.ts.

import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { cancelled, describeValue, entered, followed, idle, left, typed, type Edit, type NumberField } from "../../lib/numberEdit";
import { setRefused, type RefusalScope } from "../../state/refusedText";
import { Input } from "./index";
import styles from "./ui.module.css";

/** What the fields inside are for: text refused in the settings dialog stops
 *  Save, anywhere else it stops Start. */
export const RefusalScopeContext = createContext<RefusalScope>("run");

interface Props extends NumberField {
  /** What the screen calls the field, for the list of what is in the way. */
  label: string;
  value: number | null;
  onChange: (value: number | null) => void;
  disabled?: boolean;
  invalid?: boolean;
  placeholder?: string | undefined;
}

export function EngineeringInput({ label, value, onChange, disabled = false, invalid = false, placeholder, ...field }: Props) {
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
    update(disabled ? idle(value, field, latest.current.counted) : followed(latest.current, value, field));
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

  const showRefusal = refused !== null && !edit.open;
  return (
    <>
      <Input
        ref={input}
        value={edit.text}
        unit={field.unit === undefined ? undefined : edit.unit}
        disabled={disabled}
        invalid={invalid || showRefusal}
        aria-invalid={invalid || showRefusal || undefined}
        aria-describedby={showRefusal ? errorId : undefined}
        placeholder={placeholder}
        inputMode="decimal"
        onMouseDown={(e) => {
          // A first click enters the same way; the next one, in the field
          // already, puts the cursor where it lands.
          if (document.activeElement === e.currentTarget) return;
          e.preventDefault();
          e.currentTarget.focus();
        }}
        onFocus={() => update(entered(latest.current, value, field))}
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
      {showRefusal ? (
        <span className={styles.fieldError} id={errorId}>
          {refused} — still {describeValue(value, field)}
        </span>
      ) : null}
    </>
  );
}
