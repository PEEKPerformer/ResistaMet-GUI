// UI-only state: which view is showing, who the operator is, what the sample
// is called, whether the log is open. What of it outlives a launch is decided
// in lib/uiState.ts.

import { asStored, restoreUi, withNextSample, withOperator, withSample, withStart, withView, type UiState, type View } from "../lib/uiState";
import { keepStored, newStore, stored, useStore } from "./store.ts";

export type { UiState, View };

const LASTING_KEY = "resistamet.ui";
const LAUNCH_KEY = "resistamet.launch";

const ui = newStore(restoreUi(stored(LASTING_KEY), stored(LAUNCH_KEY, "session")), (state) => {
  const { lasting, launch } = asStored(state);
  keepStored(LASTING_KEY, lasting);
  keepStored(LAUNCH_KEY, launch, "session");
});
export const getUi = ui.get;
export const useUi = () => useStore(ui);

function set<K extends keyof UiState>(key: K, value: UiState[K]): void {
  if (ui.get()[key] !== value) ui.set({ ...ui.get(), [key]: value });
}

export const setView = (view: View): void => ui.set(withView(ui.get(), view));
export const setSampleName = (name: string): void => ui.set(withSample(ui.get(), name));
export const noteSampleStarted = (on: View, sample: string): void => ui.set(withStart(ui.get(), on, sample));
export const countUpSample = (next: string): void => ui.set(withNextSample(ui.get(), next));
export const setLogOpen = (logOpen: boolean): void => set("logOpen", logOpen);
export const setTheme = (theme: UiState["theme"]): void => set("theme", theme);

/** The operator chose their name, or another took over. */
export const setUsername = (username: string): void => ui.set(withOperator(ui.get(), username));
