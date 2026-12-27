// The status log: what the run said, each thing once with how often.

import type { LogPayload } from "../generated/events";

export const MAX_LOG_LINES = 500;

export interface LogEntry {
  seq: number;
  /** Unix seconds. */
  t: number;
  level: NonNullable<LogPayload["level"]>;
  code: string;
  message: string;
}

export interface LogLine extends LogEntry {
  /** How many times in a row it was said, and when last. */
  count: number;
  lastT: number;
}

/** A run in compliance says so at every sample; said again right after itself
 *  a line only counts up. */
export function withLine(log: readonly LogLine[], entry: LogEntry): LogLine[] {
  const last = log.at(-1);
  if (last && last.message === entry.message && last.code === entry.code && last.level === entry.level) {
    return [...log.slice(0, -1), { ...last, count: last.count + 1, lastT: entry.t }];
  }
  return [...log.slice(-MAX_LOG_LINES + 1), { ...entry, count: 1, lastT: entry.t }];
}
