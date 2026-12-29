// Where the leads of each measurement are on this PC's instrument: the probe
// may stay wired at the back while the front is free.

import type { InstrumentInfo } from "../generated/session";
import type { Mode } from "../generated/settings";

export type Side = "front" | "rear";
export type Terminals = Partial<Record<Mode, Side>>;

export const terminalsOf = (measurement: Readonly<Record<string, unknown>> | null | undefined): Terminals => (measurement?.terminals ?? {}) as Terminals;

/** The side a run of a mode will be at: session/bring_up.py's side_of. With none
 *  chosen for any mode, the instrument's FRONT/REAR key decides. */
export const sideOf = (chosen: Terminals, mode: Mode): Side | undefined => chosen[mode] ?? (Object.keys(chosen).length > 0 ? "front" : undefined);

/** A side somebody has pressed. */
export interface Pressed {
  side: Side;
  /** The profile on the screen when it had been stored; not there before. */
  storedOver?: object | null;
}

/** The side to show as chosen: the one pressed last, from the press until the
 *  profile has been read with it. Showing the one before for so long would
 *  leave no way back to it: pressing what is lit already does nothing. */
export function sideShown(pressed: Pressed | null, profile: Readonly<Record<string, unknown>> | null, mode: Mode): Side | undefined {
  const holds = pressed !== null && (pressed.storedOver === undefined || pressed.storedOver === profile);
  return holds ? pressed.side : sideOf(terminalsOf(profile), mode);
}

/** Whether a side can be chosen there: the 2400 series is told, another model
 *  is left as it is. True before any instrument has answered. */
export const canSelect = (instrument: Pick<InstrumentInfo, "model"> | null | undefined): boolean =>
  !instrument || (instrument.model !== null && instrument.model !== "2450");

/** What to say beside Start: the output comes on at the back, or no longer
 *  does, or where nobody has said here. `last` is the side of the last run. */
export function outputAt(side: Side | undefined, last: Side | undefined): string | null {
  if (side === undefined) return "The FRONT/REAR key decides the terminals.";
  return side === "rear" || (side === "front" && last === "rear") ? `Output at the ${side} terminals.` : null;
}
