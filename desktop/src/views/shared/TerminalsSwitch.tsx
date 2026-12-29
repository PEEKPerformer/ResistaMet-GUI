// Front | Rear, among the settings before Start: where a mode's leads are on
// this PC's instrument (lib/terminals.ts). Remembered at once. During a run the
// report says which the instrument has.

import { useEffect, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import { reasonText } from "../../lib/apiError";
import { canSelect, outputAt, sideOf, sideShown, terminalsOf, type Pressed, type Side } from "../../lib/terminals";
import { useInstrumentAsk } from "../../state/instrumentAsk";
import { useSession } from "../../state/session";
import { storeSide } from "../../state/terminals";
import { useUi } from "../../state/ui";
import { Reason, Segmented } from "../../ui";
import type { Run } from "./useRun";

const SIDES = [
  { value: "front", label: "Front" },
  { value: "rear", label: "Rear" },
] as const;

/** Stores a side for a mode (state/terminals.ts). */
export function useChooseSide() {
  const api = useApi();
  const { username } = useUi();
  const [error, setError] = useState<string | null>(null);
  /** Whether it is stored. */
  const choose = async (mode: Mode, side: Side): Promise<boolean> => {
    if (username === null) return false;
    try {
      await storeSide(api, username, mode, side);
      setError(null);
      return true;
    } catch (reason) {
      setError(reasonText(reason));
      return false;
    }
  };
  return { choose, error };
}

export function TerminalsSwitch({ run }: { run: Pick<Run, "mode" | "profile" | "locked"> }) {
  const { status } = useSession();
  const { asking } = useInstrumentAsk();
  const { choose, error } = useChooseSide();
  const [pressed, setPressed] = useState<Pressed | null>(null);
  const profile = useRef(run.profile);
  useEffect(() => {
    profile.current = run.profile;
  }, [run.profile]);
  if (!canSelect(status?.instrument)) return null;
  const press = async (side: Side) => {
    const mine: Pressed = { side };
    setPressed(mine);
    const stored = await choose(run.mode, side);
    setPressed((last) => (last !== mine ? last : stored ? { side, storedOver: profile.current } : null));
  };
  // Neither is lit until one is chosen: useOutputAt says what holds then.
  const side = sideShown(pressed, run.profile, run.mode) ?? ("" as Side);
  return (
    <>
      <Segmented label="Terminals" options={SIDES} value={side} onChange={(next) => void press(next)} disabled={run.locked || asking || run.profile === null} />
      {error ? <Reason>{error}</Reason> : null}
    </>
  );
}

/** Where the output will come on, for the line beside Start. */
export function useOutputAt({ profile, mode }: Pick<Run, "profile" | "mode">): string | null {
  const { status } = useSession();
  return canSelect(status?.instrument) ? outputAt(sideOf(terminalsOf(profile), mode), status?.instrument_state?.reported?.terminals) : null;
}
