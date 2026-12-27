// Whether the readings are made up. The simulator answers like the bench
// instrument, so the rail says so for as long as it is on. That is the
// backend's own word: it may have been started on it, or a person may have
// switched to it since, in this window or another.

import { useSession } from "../state/session";

export const useSimulated = (): boolean => useSession().status?.simulated === true;
