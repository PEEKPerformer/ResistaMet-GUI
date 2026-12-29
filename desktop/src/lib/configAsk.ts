// Whether the settings files can be read, and going on without them. While they
// cannot they are looked at every few seconds, so a look can still be on its way
// when somebody has decided.

import type { ConfigStatus } from "../generated/settings";
import type { ApiClient } from "./api";

type Show = (next: (shown: ConfigStatus | null) => ConfigStatus | null) => void;

/** `show` gets what is to be asked or told now; null for nothing. */
export function newConfigAsk(api: Pick<ApiClient, "configStatus" | "goOnWithDefaults">, show: Show) {
  let decided = 0;
  return {
    look: async (): Promise<void> => {
      const before = decided;
      const status = await api.configStatus();
      // From before the decision: it would ask again, and the copies that were
      // made would never be named.
      if (decided !== before) return;
      const waiting = status.unreadable.length > 0 && !status.acknowledged;
      // The copies made in this window stay on screen until they are read.
      show((shown) => (waiting ? status : shown?.acknowledged ? shown : null));
    },
    goOn: async (): Promise<void> => {
      const status = await api.goOnWithDefaults();
      decided += 1;
      show(() => status);
    },
  };
}
