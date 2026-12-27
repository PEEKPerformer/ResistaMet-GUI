// The run that Results shows, by its id, so that any screen can open one.

import { useSyncExternalStore } from "react";
import { setView } from "./ui";

let opened: string | null = null;
const listeners = new Set<() => void>();

export function setOpenedRun(id: string | null): void {
  if (id === opened) return;
  opened = id;
  for (const listener of listeners) listener();
}

/** Go to Results with this run open. */
export function openInResults(id: string): void {
  setOpenedRun(id);
  setView("results");
}

export function useOpenedRun(): string | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => opened,
  );
}
