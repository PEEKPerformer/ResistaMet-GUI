// The shell's data folder, read once at start and after each change. Null in
// a plain browser, where there is no shell, and until the shell has answered.

import { useEffect } from "react";
import type { SessionStatus } from "../generated/session";
import { changeRefusal, needsReload, type DataFolderState } from "../lib/dataFolder.ts";
import { inTauri, invokeShell } from "../shell/tauri.ts";
import { setRefused } from "./refusedText.ts";
import { keepStored, newStore, stored, useStore } from "./store.ts";

const folder = newStore<DataFolderState | null>(null);
export const setDataFolder = (next: DataFolderState): void => folder.set(next);
let requested = false;

function load(): void {
  if (requested || !inTauri()) return;
  requested = true;
  invokeShell<DataFolderState>("data_folder_state")
    .then(setDataFolder)
    .catch((reason: unknown) => {
      // Without an answer nothing is offered; the Results view still shows
      // where the files are.
      console.error("data folder:", reason);
    });
}

export function useDataFolder(): DataFolderState | null {
  useEffect(load, []);
  return useStore(folder);
}

const FIELD = "data folder";
const tellShell = (path: string) => invokeShell<DataFolderState>("set_data_folder", { path });

/** Change it. The shell first looks whether it can write there, which takes a
 *  network drive seconds, and then restarts the backend, which would stop a run
 *  begun in them: Start is off until it is over. True when the page has to
 *  reload for the new backend. */
export async function changeDataFolder(api: { status: () => Promise<SessionStatus> }, from: DataFolderState, path: string, tell = tellShell): Promise<boolean> {
  setRefused(FIELD, { scope: "run", label: "Data folder", reason: "being changed" });
  let reload = false;
  try {
    // Asked now, not read off the screen.
    const refused = changeRefusal(await api.status().catch(() => null));
    if (refused !== null) throw new Error(refused);
    const next = await tell(path);
    reload = needsReload(from, next);
    if (!reload) setDataFolder(next);
    return reload;
  } finally {
    if (!reload) setRefused(FIELD, null);
  }
}

// Whether the question has had its answer. Left at the default it is not asked
// again; about a chosen folder that is not there it is, once per launch, since
// the files go somewhere else for as long as that lasts.
const ASKED_KEY = "resistamet.dataFolderAsked";
const DISMISSED_KEY = "resistamet.dataFolderDismissed";

export const dataFolderDismissed = (state: DataFolderState): boolean =>
  (state.unavailable === null && stored(ASKED_KEY) === "1") || stored(DISMISSED_KEY, "session") === "1";

export function dismissDataFolder(state: DataFolderState): void {
  keepStored(DISMISSED_KEY, "1", "session");
  if (state.unavailable === null) keepStored(ASKED_KEY, "1");
}
