// What this window can say of the instrument's output, for the lamp.
//
// On while a run, or a measurement of the leads, may have it on, off only once
// the instrument has read back off or while a run waits with it off. Unknown is
// for real doubt; before anything has reached the instrument it is simply not
// connected.

import type { Output } from "../frame/output";
import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";
import { clockTime, formatElapsed, formatEngineering } from "./format.ts";
import { readingEnds, runGoing, usedElsewhere } from "./runState.ts";

/** Touch threshold where a profile has none: IEC 61010-1's 30 V. */
const TOUCH_V = 30;

/** The most the leads can carry with these settings, in volts: the voltage
 *  sourced, or the limit a current source runs up to when the circuit opens.
 *  Null when the settings do not say, or the instrument picks its own limit,
 *  as it does for a resistance on auto range. For show: whether a voltage is
 *  hazardous is the backend's judgement (resistamet_gui/safety.py). */
export function leadVoltage(mode: Mode, measurement: Record<string, unknown> | null): number | null {
  if (measurement === null) return null;
  const volts = (key: string): number | null => {
    const value = measurement[key];
    return typeof value === "number" && Number.isFinite(value) ? Math.abs(value) : null;
  };
  switch (mode) {
    case "resistance":
      return measurement.res_auto_range === true ? null : volts("res_voltage_compliance");
    case "source_v":
      return volts("vsource_voltage");
    case "source_i":
      return volts("isource_voltage_compliance");
    case "four_point":
      return volts("fpp_voltage_compliance");
    case "vdp":
      return volts("vdp_voltage_compliance");
    case "sweep": {
      if (measurement.sweep_source === "current") return volts("sweep_compliance");
      const [start, stop] = [volts("sweep_start"), volts("sweep_stop")];
      return start === null || stop === null ? null : Math.max(start, stop);
    }
  }
}

/** The touch threshold a run is held to. A profile that turned the warning
 *  off has not made 40 V harmless. */
export function touchThreshold(measurement: Record<string, unknown> | null): number {
  const set = measurement?.safety_voltage_warn_v;
  return typeof set === "number" && set > 0 ? set : TOUCH_V;
}

export interface OutputFacts {
  /** Null before the backend's first answer. */
  status: (Pick<SessionStatus, "state" | "mode" | "reading_ends_at"> & Partial<Pick<SessionStatus, "in_use_elsewhere">>) | null;
  /** The backend does not answer. */
  lost: boolean;
  /** The run going has got as far as its output. */
  energized: boolean;
  /** The settings that run was started with, where they are known. */
  measurement: Record<string, unknown> | null;
  /** "5 V": the limit those set. */
  limit: string | null;
  /** Its last reading: the volts, whether a limit keeps the output under them,
   *  and when it came (ms). */
  reading: { volts: number | null; below?: boolean | undefined; at: number } | null;
  /** A run or a program left the output without reading it back off. */
  inDoubt: boolean;
  /** When a person saw on the front panel that it is off, with the backend
   *  gone (ms). */
  seenOffAt: number | null;
  /** When the instrument last read back off (ms). */
  offAt: number | null;
  /** It answered, and is a model that is not asked for its output. */
  unasked: boolean;
  /** This window is asking who is there. */
  asking: boolean;
  /** The leads are being measured, or the instrument tests itself, which is no run. */
  nulling: boolean;
  /** The instrument's address; null while the settings are not read. */
  address: string | null;
  now: number;
}

export function outputOf(facts: OutputFacts): Output {
  const { status, lost, energized, inDoubt, offAt, reading, now } = facts;
  if (runGoing(status)) {
    if (lost) {
      if (facts.seenOffAt !== null) return { state: "unknown", detail: `seen off at ${clockTime(facts.seenOffAt)}`, mayBeOn: false };
      const ago = reading === null ? "contact lost" : `was on ${formatElapsed((now - reading.at) / 1000)} ago`;
      return { state: "unknown", detail: ago, mayBeOn: true };
    }
    const waiting = status!.state === "awaiting_prompt";
    // Asked in mid-run, once the instrument has confirmed that it is off again.
    if (waiting && energized) return offAt === null ? { state: "off", readBack: null } : { state: "off", readBack: clockTime(offAt) };
    if (energized) return on(facts);
    // A run's first question comes before it has touched the instrument, which
    // is as it was before the run: below.
    if (!waiting && !inDoubt) return unconnected(facts, true);
  }
  if (facts.nulling) return lost ? { state: "unknown", detail: "contact lost", mayBeOn: true } : { state: "on", volts: null, limit: null };
  if (inDoubt) return { state: "unknown", detail: "not confirmed off", mayBeOn: true };
  if (lost) return { state: "unknown", detail: "no contact", mayBeOn: false };
  if (status === null) return { state: "unconnected", connecting: true, where: "Measurement backend" };
  const elsewhere = usedElsewhere(status, facts.address);
  if (elsewhere !== null) return { state: "elsewhere", on: elsewhere.output_on };
  if (offAt !== null) return { state: "off", readBack: clockTime(offAt) };
  return facts.unasked ? { state: "unknown", detail: "not read from this model", mayBeOn: false } : unconnected(facts, facts.asking);
}

const unconnected = ({ address }: OutputFacts, connecting: boolean): Output => ({ state: "unconnected", connecting, where: address ?? "Instrument" });

function on({ status, measurement, limit, reading, now }: OutputFacts): Output {
  const { state, mode } = status!;
  const threshold = touchThreshold(measurement);
  const bound = !reading?.below ? "" : reading.volts! < 0 ? "≥ " : "≤ ";
  const reach = Math.max(mode === null ? 0 : (leadVoltage(mode, measurement) ?? 0), Math.abs(reading?.volts ?? 0));
  return {
    state: "on",
    volts: reading === null || reading.volts === null ? null : `${bound}${formatEngineering(reading.volts, "V")}`,
    limit,
    phase: state === "paused" || state === "stopping" ? state : undefined,
    offWhen: state === "stopping" ? (readingEnds(status, now) ?? undefined) : undefined,
    above: reach >= threshold ? `${threshold} V` : undefined,
  };
}
