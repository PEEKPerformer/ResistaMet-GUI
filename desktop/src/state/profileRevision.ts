// Counts the changes to stored profiles, this window's own and those it was
// told of, so that whatever was read from one is read again.

import { newStore, useStore } from "./store.ts";

const revision = newStore(0);
export const profileChanged = (): void => revision.set(revision.get() + 1);
export const useProfileRevision = () => useStore(revision);
