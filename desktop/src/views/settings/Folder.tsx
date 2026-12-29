// Where the files go on this PC: the folder the backend runs in, which an
// operator's own folder is inside unless it is a full path. The shell owns it
// (lib/dataFolder.ts). Changing it restarts the backend, so not during a run,
// and the page reloads after.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { changeRefusal, isAbsolutePath, needsReload, type DataFolderState } from "../../lib/dataFolder";
import { invokeShell } from "../../shell/tauri";
import { setDataFolder, useDataFolder } from "../../state/dataFolder";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { Dialog, Key, Notice, Reason, TextField } from "../../ui";
import { Section } from "./Section";
import styles from "./settings.module.css";
import { useAsk } from "./useAsk";

/** Choosing a folder: the path as typed or picked, and storing it. */
export function useFolderChoice(state: DataFolderState) {
  const api = useApi();
  const { status } = useSession();
  const [path, setPath] = useState(state.folder);
  const { busy, error, ask } = useAsk<"browse" | "store">();
  const target = path.trim();
  const refusal = status === null ? null : changeRefusal(status);
  return {
    path,
    setPath,
    busy: busy !== null,
    error,
    refusal,
    usable: refusal === null && isAbsolutePath(target),
    changed: target !== state.folder,
    browse: () =>
      ask("browse", async () => {
        const picked = await invokeShell<string | null>("pick_data_folder", { start: target });
        if (picked !== null) setPath(picked);
      }),
    /** Resolves once it is stored; `done` is not called if the page reloads. */
    store: (done?: () => void) =>
      ask("store", async () => {
        // Asked now, not read off the screen: the restart would stop a run.
        const refused = changeRefusal(await api.status().catch(() => null));
        if (refused !== null) throw new Error(refused);
        const next = await invokeShell<DataFolderState>("set_data_folder", { path: target });
        // Another backend: a reload is how the app learns its URL and token.
        if (needsReload(state, next)) return window.location.reload();
        setDataFolder(next);
        done?.();
      }),
  };
}

export type FolderChoice = ReturnType<typeof useFolderChoice>;

export function FolderFields({ state, choice }: { state: DataFolderState; choice: FolderChoice }) {
  return (
    <>
      {state.unavailable !== null ? (
        <Notice tone="attention" title="The chosen folder is not there">
          <p>{state.unavailable}</p>
        </Notice>
      ) : null}
      <div className={styles.line}>
        <TextField label="Folder" figures={44} value={choice.path} onChange={choice.setPath} disabled={choice.busy} />
        <Key disabled={choice.busy} onClick={() => void choice.browse()}>
          Browse
        </Key>
        <Key disabled={choice.busy || choice.path.trim() === state.default_folder} onClick={() => choice.setPath(state.default_folder)}>
          Default
        </Key>
      </div>
      {state.default_is_fallback ? <p>The Documents folder cannot be used.</p> : null}
      {state.legacy !== null ? <p>Files of versions 2.0.0-1 to -3 are still in {state.legacy}.</p> : null}
      {choice.refusal !== null ? <Reason>{choice.refusal}</Reason> : null}
      {choice.error ? <Reason>{choice.error}</Reason> : null}
    </>
  );
}

export function Folder() {
  const state = useDataFolder();
  return (
    <Section title="Data folder" note="For this PC. Each operator has a folder in it.">
      {state?.managed ? <Chooser key={state.folder} state={state} /> : <Unmanaged />}
    </Section>
  );
}

function Chooser({ state }: { state: DataFolderState }) {
  const choice = useFolderChoice(state);
  return (
    <>
      <FolderFields state={state} choice={choice} />
      <div className={styles.line}>
        {choice.changed ? (
          <Key kind="primary" disabled={choice.busy || !choice.usable} onClick={() => void choice.store()}>
            {choice.busy ? "Changing" : "Use this folder"}
          </Key>
        ) : null}
        <p>Files already written stay where they are.</p>
      </div>
    </>
  );
}

/** A source checkout, or a plain browser: the folder is where the backend was
 *  started, and there is nothing to choose. */
function Unmanaged() {
  const api = useApi();
  const { username } = useUi();
  const [root, setRoot] = useState<string | null>(null);
  useEffect(() => void api.resultsDirectory(username).then((reply) => setRoot(reply.root), () => setRoot(null)), [api, username]);
  return (
    <>
      <p className={styles.path}>{root ?? "Not known"}</p>
      <p>Set by where the backend was started.</p>
    </>
  );
}

/** Before anything is measured, when no folder was ever chosen or the chosen
 *  one is not there. */
export function FolderDialog({ state, onClose }: { state: DataFolderState; onClose: () => void }) {
  const choice = useFolderChoice(state);
  return (
    <Dialog
      title="Where do the files go?"
      onClose={choice.busy ? undefined : onClose}
      actions={
        <Key kind="primary" disabled={choice.busy || !choice.usable} onClick={() => void choice.store(onClose)}>
          {choice.busy ? "Changing" : "Use this folder"}
        </Key>
      }
    >
      <div className={styles.stack}>
        <FolderFields state={state} choice={choice} />
      </div>
    </Dialog>
  );
}
