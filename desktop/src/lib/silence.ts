// A run whose readings have stopped coming although nothing says why: the
// instrument, the drive its file is on or the PC itself holds it up. The number
// on screen then looks like a steady sample, with the output on.

import type { SessionStatus } from "../generated/session";
import { isContinuous } from "./runState.ts";

export interface Silence {
  status: Pick<SessionStatus, "state" | "mode" | "reading_ends_at">;
  /** The run's measurement settings; empty where this window did not see them. */
  settings: Record<string, unknown>;
  /** When the output had come on and began to settle; null before that (ms). */
  settlingSince: number | null;
  /** Since when the run has been measuring, by this window: a pause ends it (ms). */
  runningSince: number;
  /** The run's last reading. */
  latest: { receivedAt: number; elapsedS: number; count: number } | null;
}

/** What a reading may be late by before it is missed: a retry, a slow drive. */
const LATE_MS = 5000;

/** The slowest rate there is, for a run whose own is not known. */
const SLOWEST_HZ = 0.1;

const seconds = (value: unknown, otherwise: number): number => (typeof value === "number" && value > 0 ? value : otherwise);

/** For how many seconds a reading has been missing; null while none is. */
export function silentFor({ status, settings, settlingSince, runningSince, latest }: Silence, now: number): number | null {
  // A run that was stopped can still hang in the reading it has begun.
  if ((status.state !== "running" && status.state !== "stopping") || status.mode === null || !isContinuous(status.mode)) return null;
  const reversal = settings.fpp_delta_mode === true ? 2 * seconds(settings.fpp_delta_settling, 0) : 0;
  const asked = 1 / seconds(settings.sampling_rate, SLOWEST_HZ) + reversal;
  // The instrument can need longer than was asked for: the readings so far tell.
  const every = latest === null ? asked : Math.max(asked, latest.elapsedS / latest.count);
  const last = latest?.receivedAt ?? (settlingSince === null ? null : settlingSince + 1000 * seconds(settings.settling_time, 0));
  if (last === null) return null;
  const since = Math.max(last, runningSince, 0);
  if (now - Math.max(since, (status.reading_ends_at ?? 0) * 1000) < LATE_MS + 1000 * every) return null;
  return Math.floor((now - since) / 1000);
}
