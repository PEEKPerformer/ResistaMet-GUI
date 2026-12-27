// What a run asks for, for the tests and the gallery.

import type { Ask } from "./operating.ts";

export const amps = (level: number | null, limit: number | null): Ask => ({
  source: "current",
  drive: { kind: "level", level },
  limit,
});
export const volts = (level: number, limit: number): Ask => ({ source: "voltage", drive: { kind: "level", level }, limit });
export const reversal = (level: number, limit: number): Ask => ({
  source: "current",
  drive: { kind: "reversal", level },
  limit,
});
export const sweep = (source: Ask["source"], start: number, stop: number, limit: number): Ask => ({
  source,
  drive: { kind: "sweep", start, stop },
  limit,
});
