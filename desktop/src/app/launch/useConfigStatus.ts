// Whether the backend could read its settings files. Asked when the window
// opens and whenever a backend is there again, since that may be another
// process with the files as they are now.

import { useCallback, useEffect, useState } from "react";
import type { ConfigStatus } from "../../generated/settings";
import { useSession } from "../../state/session";
import { useApi } from "../AppContext";

/** The usual cause is a sync that has not finished. The backend reads the
 *  files again each time it is asked. */
const LOOK_AGAIN_MS = 3000;

export interface Config {
  /** The first answer is in, or did not come. */
  asked: boolean;
  /** Files that cannot be read, and nobody has said to go on without them;
   *  or somebody just has, and is being told where the copies are. */
  pending: ConfigStatus | null;
  /** Look again now. */
  look: () => Promise<void>;
  /** Go on with the defaults. */
  goOn: () => Promise<void>;
  /** The copies have been read about. */
  done: () => void;
}

export function useConfigStatus(): Config {
  const api = useApi();
  const { backendReachable } = useSession();
  const [asked, setAsked] = useState(false);
  const [pending, setPending] = useState<ConfigStatus | null>(null);

  const look = useCallback(async () => {
    const status = await api.configStatus();
    setPending((shown) => {
      const waiting = status.unreadable.length > 0 && !status.acknowledged;
      // The copies made in this window stay on screen until they are read.
      return waiting ? status : shown?.acknowledged ? shown : null;
    });
  }, [api]);

  useEffect(() => {
    if (backendReachable !== true) return;
    // No answer is no reason to keep anybody from saying who they are.
    void look()
      .catch(() => undefined)
      .finally(() => setAsked(true));
  }, [backendReachable, look]);

  const waiting = pending !== null && !pending.acknowledged;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void look().catch(() => undefined), LOOK_AGAIN_MS);
    return () => clearInterval(timer);
  }, [waiting, look]);

  const goOn = async () => setPending(await api.goOnWithDefaults());
  return { asked, pending, look, goOn, done: () => setPending(null) };
}
