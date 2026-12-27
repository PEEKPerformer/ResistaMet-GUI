// The operator saw on the front panel that the output is off, and the backend
// was gone. It is told as soon as it is back, for the instrument the run was
// on and only if nothing has turned that output on since.

import { useEffect } from "react";
import { noteSeenOff, useSession } from "../../state/session";
import { useApi } from "../AppContext";

export function useTellSeenOff(): void {
  const api = useApi();
  const { seenOffAt, backendReachable, status, instrument } = useSession();
  useEffect(() => {
    if (seenOffAt === null || backendReachable !== true || status === null) return;
    noteSeenOff(null);
    const seen = status.output_may_be_on?.find(({ address, since }) => address === instrument?.address && since !== null && since * 1000 < seenOffAt);
    // Refused, it stays on the list, and the list is on screen.
    if (seen) api.outputChecked(seen.address).catch(() => undefined);
  }, [api, seenOffAt, backendReachable, status, instrument]);
}
