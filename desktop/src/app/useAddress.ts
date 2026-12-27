// Where the next run will look for the instrument: this computer's address, as
// it comes with the operator's settings.

import { useEffect, useState } from "react";
import { useProfileRevision } from "../state/profileRevision";
import { useSession } from "../state/session";
import { useUi } from "../state/ui";
import { useApi } from "./AppContext";

export function useAddress(): string | null {
  const api = useApi();
  const { username } = useUi();
  const { backendReachable, status } = useSession();
  // A run reads the settings afresh, which another window may have changed.
  const run = status?.run_id ?? null;
  const revision = useProfileRevision();
  const [address, setAddress] = useState<string | null>(null);
  useEffect(() => {
    if (username === null || backendReachable !== true) return;
    let stale = false;
    const show = (to: unknown) => {
      if (!stale) setAddress(typeof to === "string" && to !== "" ? to : null);
    };
    api.profile(username).then(
      ({ measurement }) => show(measurement?.gpib_address),
      () => show(null),
    );
    return () => {
      stale = true;
    };
  }, [api, username, backendReachable, revision, run]);
  return address;
}
