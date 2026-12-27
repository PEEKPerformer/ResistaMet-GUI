// What a run is called, and which entry of the rail it belongs to. A run that
// carries out a named test is that test's, not its mode's.

import type { SessionStatus } from "../generated/session";
import { MODE_LABEL } from "./fields.ts";

type Going = Pick<SessionStatus, "mode" | "test">;

export function runTitle({ mode, test }: Going): string {
  return test?.title ?? (mode === null ? "Run" : MODE_LABEL[mode]);
}

/** The view to mark as running: the test's own where there is one. */
export function runView<Id extends string>({ mode, test }: Going, views: readonly { id: Id }[]): Id | null {
  const own = (id: string | undefined) => views.find((view) => view.id === id)?.id;
  return own(test?.id) ?? own(mode ?? undefined) ?? null;
}
