// Storing where a mode's leads are (lib/terminals.ts). One after the other, in
// the order they were chosen: each is stored with the other modes' as they are
// then. Start is off until the last of them is stored, since a run goes by what
// is stored.

import type { ApiClient } from "../lib/api";
import type { Mode } from "../generated/settings";
import { terminalsOf, type Side, type Terminals } from "../lib/terminals.ts";
import { profileChanged } from "./profileRevision.ts";
import { holdingStart } from "./refusedText.ts";

let last: Promise<unknown> = Promise.resolve();

export function storeSide(api: Pick<ApiClient, "profile" | "patchProfile">, username: string, mode: Mode, side: Side): Promise<void> {
  const stored = last.then(async () => {
    // The others as they are now, not as this screen last read them.
    const { measurement } = await api.profile(username);
    const terminals: Terminals = { ...terminalsOf(measurement), [mode]: side };
    await api.patchProfile(username, { measurement: { terminals } });
    profileChanged();
  });
  last = stored.catch(() => undefined);
  return holdingStart("Terminals", "being stored", () => stored);
}
