// Start and Stop pressed one after the other, faster than they are answered.
//
// A start can have something to read first: the map of a film on a network drive
// takes seconds. A Stop pressed in them finds no run to stop, and the run must
// not begin after it.

import type { ApiClient, StartRequest } from "../lib/api";

let stops = 0;

/** Stop was pressed. */
export function noteStop(): void {
  stops += 1;
}

/** Start the run that `prepare` comes to. Null when Stop was pressed meanwhile:
 *  then it was not asked for. */
export async function startUnlessStopped(api: Pick<ApiClient, "start" | "stop">, prepare: () => Promise<StartRequest>): Promise<{ run_id: string } | null> {
  const before = stops;
  const request = await prepare();
  if (stops !== before) return null;
  const started = await api.start(request);
  // That Stop can have got there before the start did.
  if (stops !== before) await api.stop();
  return started;
}
