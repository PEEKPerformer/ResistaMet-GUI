// How the record of runs was last looked at, so that a look at another screen
// loses neither the search nor the runs ticked to be compared.

import { newStore, useStore } from "./store.ts";

export type Face = "plot" | "settings" | "file";

export interface RecordState {
  search: string;
  /** Everyone's runs, not only the operator's. */
  everyone: boolean;
  bySample: boolean;
  /** How many runs the list may hold; it grows when more are asked for. */
  limit: number;
  /** What of an open run is shown: going from run to run keeps it. */
  face: Face;
  /** Ids ticked to be compared, in the order they were. */
  ticked: readonly string[];
  /** The ticked runs are shown, not the open one: whichever was asked for last. */
  comparing: boolean;
}

export const PAGE = 200;
/** As many as the backend lists at once; past that a search is the way. */
export const LIST_MAX = 5000;

const state = newStore<RecordState>({ search: "", everyone: false, bySample: false, limit: PAGE, face: "plot", ticked: [], comparing: false });

export const changeRecord = (change: Partial<RecordState>): void => state.set({ ...state.get(), ...change });
export const useRecordState = () => useStore(state);

export function tick(id: string, on: boolean): void {
  const others = state.get().ticked.filter((one) => one !== id);
  const ticked = on ? [...others, id] : others;
  changeRecord({ ticked, comparing: ticked.length > 1 });
}
