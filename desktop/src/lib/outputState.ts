// What a run has on the leads, as far as this window can know it.

import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";
import { formatEngineering } from "./format.ts";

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

/** A run asks its questions with the output off, and at no other time is it
 *  known to be: a pause stops the readings, not the source. */
export function outputText(state: SessionStatus["state"], upToV: number | null, lost: boolean): string {
  if (lost) return "Output may still be ON";
  if (state === "awaiting_prompt") return "Output off";
  return upToV === null ? "Output on" : `Output on, up to ${formatEngineering(upToV, "V")}`;
}
