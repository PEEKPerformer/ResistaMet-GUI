// The run that Results shows, by its id, so that any screen can open one.

import { setView } from "./ui";
import { newStore, useStore } from "./store.ts";

const opened = newStore<string | null>(null);
export const setOpenedRun = opened.set;
export const useOpenedRun = () => useStore(opened);

/** Go to Results with this run open. */
export function openInResults(id: string): void {
  setOpenedRun(id);
  setView("results");
}
