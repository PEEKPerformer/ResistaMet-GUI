// The backend's word on the settings on screen.

import type { Resolved } from "./api";

export type SettingsCheck =
  | { state: "waiting" }
  | { state: "answered"; resolved: Resolved }
  /** No word: the profile could not be read, or the check could not be made. */
  | { state: "failed"; reason: string };

export const WAITING: SettingsCheck = { state: "waiting" };
