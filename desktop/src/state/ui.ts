// UI-only state: which view is showing, who the operator is, what the sample
// is called, whether the log is open. What of it outlives a launch is decided
// in lib/uiState.ts.

import { useSyncExternalStore } from "react";
import { asStored, restoreUi, withOperator, type UiState, type View } from "../lib/uiState";

export type { UiState, View };

const LASTING_KEY = "resistamet.ui";
const LAUNCH_KEY = "resistamet.launch";

function load(): UiState {
  try {
    return restoreUi(localStorage.getItem(LASTING_KEY), sessionStorage.getItem(LAUNCH_KEY));
  } catch {
    return restoreUi(null, null);
  }
}

let state: UiState = load();
const listeners = new Set<() => void>();

function publish(next: UiState): void {
  if (next === state) return;
  state = next;
  try {
    const { lasting, launch } = asStored(next);
    localStorage.setItem(LASTING_KEY, lasting);
    sessionStorage.setItem(LAUNCH_KEY, launch);
  } catch {
    // storage full or unavailable; the session still works
  }
  for (const listener of listeners) listener();
}

export function useUi(): UiState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
    () => state,
  );
}

export function getUi(): UiState {
  return state;
}

function set<K extends keyof UiState>(key: K, value: UiState[K]): void {
  if (state[key] !== value) publish({ ...state, [key]: value });
}

/** The view Settings were opened from. */
let before: View = "resistance";
export function setView(view: View): void {
  if (view === "settings" && state.view !== "settings") before = state.view;
  set("view", view);
}
export const leaveSettings = (): void => set("view", before);
export const setSampleName = (sampleName: string): void => set("sampleName", sampleName);
export const setLogOpen = (logOpen: boolean): void => set("logOpen", logOpen);
export const setTheme = (theme: UiState["theme"]): void => set("theme", theme);

/** The operator chose their name, or another took over. */
export const setUsername = (username: string): void => publish(withOperator(state, username));
