// Who is measuring. Profiles live on the backend; this picks one or makes one.
// Opens on its own at each launch, with whoever was last a press of Enter
// away, and cannot be dismissed until somebody is chosen — every file the run
// writes is filed under the operator.

import { useEffect, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { reasonText } from "../../lib/apiError";
import { setUsername, useUi } from "../../state/ui";
import { Button, Dialog, Input } from "../ui";
import { Icons } from "../icons";
import styles from "./dialogs.module.css";

interface Props {
  onClose: () => void;
}

export function UserPicker({ onClose }: Props) {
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
  const offeredItem = useRef<HTMLButtonElement>(null);
  useEffect(() => offeredItem.current?.focus(), [offered]);

  const choose = async (name: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.addUser(name);
      setUsername(name);
      onClose();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };

  const canDismiss = ui.username !== null;

  return (
    <Dialog
      title="Operator"
      onClose={canDismiss ? onClose : undefined}
      dismissable={canDismiss}
      footer={
        canDismiss ? (
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
        ) : null
      }
    >
      {users === null && error === null ? <div className={styles.muted}>Loading…</div> : null}
      {users !== null ? (
        <ul className={styles.userList}>
          {users.map((name) => (
            <li key={name}>
              <button
                type="button"
                className={styles.userItem}
                ref={name === offered ? offeredItem : undefined}
                data-selected={name === offered}
                disabled={busy}
                onClick={() => void choose(name)}
              >
                <Icons.user />
                <span>{name}</span>
                {name === offered ? <Icons.check size={14} /> : null}
              </button>
            </li>
          ))}
          {users.length === 0 ? <li className={styles.muted}>No profiles yet.</li> : null}
        </ul>
      ) : null}
      <form
        className={styles.newUser}
        onSubmit={(e) => {
          e.preventDefault();
          const name = draft.trim();
          if (name) void choose(name);
        }}
      >
        <Input
          value={draft}
          placeholder="New profile name"
          onChange={(e) => setDraft(e.target.value)}
          disabled={busy}
          autoFocus={users !== null && users.length === 0}
        />
        <Button type="submit" variant="primary" disabled={busy || draft.trim() === ""}>
          Add
        </Button>
      </form>
      {error ? <div className={styles.error}>{error}</div> : null}
    </Dialog>
  );
}
