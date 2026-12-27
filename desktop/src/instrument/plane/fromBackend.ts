// The backend's settings and samples as the plane takes them.

import type { Mode } from "../../generated/settings.ts";
import { heldQuantity } from "../../lib/continuous/reading.ts";
import { isOwnLimit } from "../../lib/reading.ts";
import type { Ask, Reading } from "./operating.ts";

/** What a mode's `measurement` settings ask for. Every mode sources one
 *  quantity and limits the other; the settings only call them by different
 *  names. Null when a value the ask needs is missing or not a number. */
export function askFor(mode: Mode, settings: Readonly<Record<string, unknown>>): Ask | null {
  const number = (key: string): number => {
    const value = settings[key];
    return typeof value === "number" ? value : NaN;
  };
  const ask = ((): Ask => {
    switch (mode) {
      case "resistance":
        // Auto-ohms uses neither the current nor the limit that is set.
        return settings["res_auto_range"] === true
          ? {
              source: "current",
              drive: { kind: "level", level: null },
              limit: null,
              unused: { level: number("res_test_current"), limit: number("res_voltage_compliance") },
            }
          : {
              source: "current",
              drive: { kind: "level", level: number("res_test_current") },
              limit: number("res_voltage_compliance"),
            };
      case "source_v":
        return {
          source: "voltage",
          drive: { kind: "level", level: number("vsource_voltage") },
          limit: number("vsource_current_compliance"),
        };
      case "source_i":
        return {
          source: "current",
          drive: { kind: "level", level: number("isource_current") },
          limit: number("isource_voltage_compliance"),
        };
      case "four_point":
        return {
          source: "current",
          drive: { kind: settings["fpp_delta_mode"] === true ? "reversal" : "level", level: number("fpp_current") },
          limit: number("fpp_voltage_compliance"),
        };
      case "vdp":
        // F76 reads every wiring at both polarities.
        return {
          source: "current",
          drive: { kind: "reversal", level: number("vdp_current") },
          limit: number("vdp_voltage_compliance"),
        };
      case "sweep":
        return {
          source: settings["sweep_source"] === "current" ? "current" : "voltage",
          drive: { kind: "sweep", start: number("sweep_start"), stop: number("sweep_stop") },
          limit: number("sweep_compliance"),
        };
    }
  })();
  const { drive } = ask;
  const values = drive.kind === "sweep" ? [drive.start, drive.stop, ask.limit] : [drive.level, ask.limit];
  return values.some(Number.isNaN) ? null : ask;
}

/** A sample as a reading. The four-point probe derives its V / I and carries
 *  the uncertainties with it; the other modes send them as values, where they
 *  have them. Null for a sample without a voltage and a current. */
export function readingFrom(sample: {
  mode?: string | null | undefined;
  values: Readonly<Record<string, unknown>>;
  derived?: Readonly<Record<string, unknown>> | null | undefined;
  compliance: string;
}): Reading | null {
  const { values, derived } = sample;
  const number = (value: unknown): number | null => (typeof value === "number" ? value : null);
  const [v, i] = [number(values["voltage"]), number(values["current"])];
  // The instrument was not doing what was asked, so V / I is not of the sample.
  if (v === null || i === null || sample.compliance === "STATE_MISMATCH") return null;
  return {
    v,
    i,
    ohms: number(derived?.["ratio"] ?? values["resistance"]),
    uV: number(derived?.["v_unc"] ?? values["voltage_unc"]),
    uI: number(derived?.["i_unc"] ?? values["current_unc"]),
    atLimit: isOwnLimit(sample.compliance),
    // Only here is the voltage not one that was read.
    below: sample.mode === "source_v" && heldQuantity("source_v", sample.compliance) !== null,
  };
}
