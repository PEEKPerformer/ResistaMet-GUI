// Front | Rear, among the settings before Start: where a mode's leads are on
// this PC's instrument (lib/terminals.ts). Remembered at once. During a run the
// report says which the instrument has.

import { useId, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import { reasonText } from "../../lib/apiError";
import { canSelect, outputAt, sideOf, terminalsOf, type Side, type Terminals } from "../../lib/terminals";
import { useInstrumentAsk } from "../../state/instrumentAsk";
import { profileChanged } from "../../state/profileRevision";
import { setRefused } from "../../state/refusedText";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { Reason, Segmented } from "../../ui";
import type { Run } from "./useRun";

const SIDES = [
  { value: "front", label: "Front" },
  { value: "rear", label: "Rear" },
] as const;

/** Stores a side for a mode. Start is off until it is stored: a run goes by
 *  what is stored. */
export function useChooseSide() {
  const api = useApi();
  const { username } = useUi();
  const id = useId();
  const [error, setError] = useState<string | null>(null);
  const choose = async (mode: Mode, side: Side) => {
    if (username === null) return;
    setRefused(id, { scope: "run", label: "Terminals", reason: "being stored" });
    try {
      // The others as they are now, not as this screen last read them.
      const { measurement } = await api.profile(username);
      const terminals: Terminals = { ...terminalsOf(measurement), [mode]: side };
      await api.patchProfile(username, { measurement: { terminals } });
      setError(null);
      profileChanged();
    } catch (reason) {
      setError(reasonText(reason));
    } finally {
      setRefused(id, null);
    }
  };
  return { choose, error };
}

export function TerminalsSwitch({ run }: { run: Pick<Run, "mode" | "profile" | "locked"> }) {
  const { status } = useSession();
  const { asking } = useInstrumentAsk();
  const { choose, error } = useChooseSide();
  if (!canSelect(status?.instrument)) return null;
  // Neither is lit until one is chosen: useOutputAt says what holds then.
  const side = sideOf(terminalsOf(run.profile), run.mode) ?? ("" as Side);
  return (
    <>
      <Segmented label="Terminals" options={SIDES} value={side} onChange={(next) => void choose(run.mode, next)} disabled={run.locked || asking || run.profile === null} />
      {error ? <Reason>{error}</Reason> : null}
    </>
  );
}

/** Where the output will come on, for the line beside Start. */
export function useOutputAt({ profile, mode }: Pick<Run, "profile" | "mode">): string | null {
  const { status } = useSession();
  return canSelect(status?.instrument) ? outputAt(sideOf(terminalsOf(profile), mode), status?.instrument_state?.reported?.terminals) : null;
}
