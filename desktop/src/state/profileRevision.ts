// Counts the changes to stored profiles, this window's own and those it was
// told of, so that whatever was read from one is read again.

import { useSyncExternalStore } from "react";

let revision = 0;
const listeners = new Set<() => void>();

export function profileChanged(): void {
  revision += 1;
  for (const listener of listeners) listener();
}

export function useProfileRevision(): number {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => revision,
  );
}
