// What a run is called, and whose entry of the rail it is. A run that carries
// out a named test is that test's, not its mode's.

import type { SessionStatus } from "../generated/session";
import { MODE_LABEL } from "./fields.ts";
import type { View } from "./uiState.ts";

type Going = Pick<SessionStatus, "mode" | "test">;

export function runTitle({ mode, test }: Going): string {
  return test?.title ?? (mode === null ? "Run" : MODE_LABEL[mode]);
}

/** The screen the run is on. */
export const runView = ({ mode, test }: Going): View | null => (test ? `test:${test.id}` : mode);
