// A first launch: one page, and nothing to answer on it but a name. Where the
// files will go is said beside it, and the operators of version 1 can be
// brought in instead.

import { useEffect, useRef, useState, type FormEvent } from "react";
import type { DataFolderState } from "../../lib/dataFolder";
import { Dialog, Key, Reason, TextField } from "../../ui";
import { FolderFields, useFolderChoice } from "../../views/settings/Folder";
import styles from "../../views/settings/settings.module.css";
import { useAsk } from "../../views/settings/useAsk";
import { Import } from "../../views/settings/Version1";

export function FirstLaunch({ folder, onName }: { folder: DataFolderState | null; onName: (name: string) => Promise<void> }) {
  const [importing, setImporting] = useState(false);
  if (importing) {
    // With operators brought in, Launch asks which of them is measuring.
    return (
      <Dialog title="Version 1 settings" width="wide" onClose={() => setImporting(false)}>
        <Import />
      </Dialog>
    );
  }
  return <NameAndFolder folder={folder} onName={onName} onImport={() => setImporting(true)} />;
}

function NameAndFolder({ folder, onName, onImport }: { folder: DataFolderState | null; onName: (name: string) => Promise<void>; onImport: () => void }) {
  const [name, setName] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const { busy, error, ask } = useAsk();
  useEffect(() => input.current?.focus(), []);
  return (
    <Dialog
      title="Who is measuring?"
      actions={
        <>
          <Key onClick={onImport}>Bring in version 1 settings</Key>
          <Key kind="primary" type="submit" form="first-launch" disabled={busy !== null || name.trim() === ""}>
            Go on
          </Key>
        </>
      }
    >
      <div className={styles.stack}>
        <form
          id="first-launch"
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            if (name.trim()) void ask("name", () => onName(name.trim()));
          }}
        >
          <TextField label="Name" figures={24} value={name} onChange={setName} inputRef={input} disabled={busy !== null} />
        </form>
        {folder ? <FolderLine state={folder} /> : <p>Every file goes to a folder of that name.</p>}
        {error ? <Reason>{error}</Reason> : null}
      </div>
    </Dialog>
  );
}

/** Where the files will go. Going on accepts it; the choice is not stored
 *  until somebody makes it, here or in Settings. */
function FolderLine({ state }: { state: DataFolderState }) {
  const [changing, setChanging] = useState(state.unavailable !== null);
  const choice = useFolderChoice(state);
  if (changing) {
    return (
      <>
        <FolderFields state={state} choice={choice} />
        <div>
          <Key disabled={choice.busy || !choice.usable} onClick={() => void choice.store(() => setChanging(false))}>
            {choice.busy ? "Changing" : "Use this folder"}
          </Key>
        </div>
      </>
    );
  }
  return (
    <div className={styles.line}>
      <p>
        Files go to <span className={styles.path}>{state.folder}</span>, in a folder of that name.
      </p>
      <Key size="small" onClick={() => setChanging(true)}>
        Change folder
      </Key>
    </div>
  );
}
