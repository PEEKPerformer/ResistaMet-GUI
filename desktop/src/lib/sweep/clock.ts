// How long a sweep still takes. The instrument runs a leg as one block and
// says nothing until it is over, so this is the backend's estimate against
// the clock; once the first leg is over, its own length is the better guess
// for the second.

import { formatElapsed } from "../format.ts";

export interface SweepClock {
  /** When the first leg began and when the second did, Unix seconds. */
  startedAt: number;
  backAt: number | null;
  /** The backend's estimate for every leg. */
  durationS: number | null;
}

/** Seconds, below zero once the estimate is passed; null without one. */
export function timeLeft({ startedAt, backAt, durationS }: SweepClock, now: number): number | null {
  if (backAt !== null) return backAt - startedAt - (now - backAt);
  return durationS === null ? null : durationS - (now - startedAt);
}

export function timeLeftWords(clock: SweepClock, now: number): string {
  const left = timeLeft(clock, now);
  if (left === null) return `${formatElapsed(now - clock.startedAt)} so far`;
  if (left < 0) return `${formatElapsed(-left)} past the estimate`;
  return `about ${formatElapsed(Math.ceil(left))} left`;
}
