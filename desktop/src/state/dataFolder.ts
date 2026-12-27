// The shell's data folder, read once at start and after each change. Null in
// a plain browser, where there is no shell, and until the shell has answered.

import { useEffect } from "react";
import type { DataFolderState } from "../lib/dataFolder";
import { inTauri, invokeShell } from "../shell/tauri";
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
