// Who is measuring. Every file a run writes is filed under the operator, so
// it is asked at each launch, with whoever was last one press of Enter away,
// and there is no way past it until somebody is chosen.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { reasonText } from "../../lib/apiError";
import { useUi } from "../../state/ui";
import { Dialog, Key, Notice, TextField } from "../../ui";
import type { Operators } from "./useOperators";
import styles from "./WhoIsMeasuring.module.css";

interface Props {
  operators: Operators;
  onChoose: (name: string) => Promise<void>;
  onClose: () => void;
}

export function WhoIsMeasuring({ operators, onChoose, onClose }: Props) {
  const ui = useUi();
  const { users, last } = operators;
  const [draft, setDraft] = useState("");
  const [error, setError] = useState(operators.error);
  const [busy, setBusy] = useState(false);

  // Who was last at this window, else on this machine.
  const offered = [ui.username, ui.lastUsername, last].find((name) => name !== null && users.includes(name)) ?? null;
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => list.current?.querySelector<HTMLElement>("[data-offered=true] button")?.focus(), []);

  const choose = async (name: string) => {
    setBusy(true);
    setError(null);
    try {
      await onChoose(name);
    } catch (e) {
      setError(reasonText(e));
      setBusy(false);
    }
  };
  const add = (e: FormEvent) => {
    e.preventDefault();
    if (draft.trim() !== "") void choose(draft.trim());
  };

  return (
    <Dialog title="Who is measuring?" onClose={ui.username === null ? undefined : onClose}>
      {users.length > 0 ? (
        <ul ref={list} className={styles.names}>
          {users.map((name) => (
            <li key={name} data-offered={name === offered}>
              <Key size="large" kind={name === offered ? "primary" : "plain"} disabled={busy} onClick={() => void choose(name)}>
                {name}
              </Key>
            </li>
          ))}
        </ul>
      ) : null}
      <form className={styles.add} autoComplete="off" onSubmit={add}>
        <TextField label="New operator" placeholder="name" value={draft} onChange={setDraft} disabled={busy} />
        <Key type="submit" disabled={busy || draft.trim() === ""}>
          Add
        </Key>
      </form>
      {error ? <Notice tone="alarm" title={error} /> : null}
    </Dialog>
  );
}
