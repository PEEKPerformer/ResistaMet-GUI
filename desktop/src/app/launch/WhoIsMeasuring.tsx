// Who is measuring. Every file a run writes is filed under the operator, so
// it is asked at each launch, with whoever was last one press of Enter away,
// and there is no way past it until somebody is chosen.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { reasonText } from "../../lib/apiError";
import { setUsername, useUi } from "../../state/ui";
import { Dialog, Key, Notice, TextField } from "../../ui";
import { useApi } from "../AppContext";
import styles from "./WhoIsMeasuring.module.css";

export function WhoIsMeasuring({ onClose }: { onClose: () => void }) {
  const api = useApi();
  const ui = useUi();
  const [users, setUsers] = useState<string[] | null>(null);
  const [lastUser, setLastUser] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .users()
      .then(({ users, last_user }) => {
        setUsers(users);
        setLastUser(last_user);
      })
      .catch((e: unknown) => setError(reasonText(e)));
  }, [api]);

  // Who was last at this window, else on this machine.
  const offered = [ui.username, ui.lastUsername, lastUser].find((name) => name !== null && users?.includes(name)) ?? null;
  const list = useRef<HTMLUListElement>(null);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (users === null) return;
    const first = list.current?.querySelector<HTMLElement>("[data-offered=true] button");
    (first ?? (users.length === 0 ? field.current : null))?.focus();
  }, [users]);

  const choose = async (name: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.addUser(name);
      setUsername(name);
      onClose();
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
      {users !== null && users.length > 0 ? (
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
        <TextField label={users?.length === 0 ? "First operator" : "New operator"} placeholder="name" value={draft} onChange={setDraft} disabled={busy} inputRef={field} />
        <Key type="submit" disabled={busy || draft.trim() === ""}>
          Add
        </Key>
      </form>
      {error ? <Notice tone="alarm" title={error} /> : null}
    </Dialog>
  );
}
