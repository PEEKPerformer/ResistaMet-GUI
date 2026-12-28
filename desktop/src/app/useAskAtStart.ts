// The instrument is asked who it is when the window opens, so that the lamp
// says from the first minute whether it is there. Once: whatever comes of it,
// the next one is for a person to ask.

import { useEffect, useRef } from "react";
import { askInstrument, mayAskAtStart } from "../state/instrumentAsk";
import { useSession } from "../state/session";
import { useApi } from "./AppContext";

/** `address`: null while the settings are not read. */
export function useAskAtStart(address: string | null): void {
  const api = useApi();
  const { status, instrument } = useSession();
  const decided = useRef(false);
  useEffect(() => {
    if (decided.current || status === null || address === null) return;
    decided.current = true;
    if (mayAskAtStart(status, instrument)) void askInstrument(api, address);
  }, [api, address, status, instrument]);
}
