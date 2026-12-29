// UI-only state: which view is showing, who the operator is, what the sample
// is called, whether the log is open. What of it outlives a launch is decided
// in lib/uiState.ts.

import { asStored, nameOn, restoreUi, withListed, withOperator, withResult, withSample, withStart, type UiState, type View } from "../lib/uiState.ts";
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
/** `sampleName`: what stands in the field of the screen that is open. */
export const useUi = () => {
  const state = useStore(ui);
  return { ...state, sampleName: nameOn(state, state.view) };
};

function set<K extends keyof UiState>(key: K, value: UiState[K]): void {
  if (ui.get()[key] !== value) ui.set({ ...ui.get(), [key]: value });
}

export const setView = (view: View): void => set("view", view);
/** To another screen when something is over, unless the person who was at
 *  `from` when it began has gone to one, or has made way for another. */
export function goOnTo(view: View, from: Pick<UiState, "view" | "username">): void {
  if (ui.get().view === from.view && ui.get().username === from.username) setView(view);
}
export const setSampleName = (name: string): void => ui.set(withSample(ui.get(), name));
export const noteSampleStarted = (runId: string, on: View, sample: string): void => ui.set(withStart(ui.get(), runId, on, sample));
export const noteSampleMeasured = (runId: string | null, sample: string | null): void => ui.set(withResult(ui.get(), runId, sample));
export const passOver = (names: readonly string[]): void => ui.set(withListed(ui.get(), names));
export const setLogOpen = (logOpen: boolean): void => set("logOpen", logOpen);
export const setTheme = (theme: UiState["theme"]): void => set("theme", theme);

/** The operator chose their name, or another took over. */
export const setUsername = (username: string): void => ui.set(withOperator(ui.get(), username));
