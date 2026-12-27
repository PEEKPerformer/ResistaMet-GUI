// A finished run as the plane takes the last one, from its file's own header
// and result.

import type { LastRun } from "../../instrument/plane/planeWords";
import { askFor } from "../../instrument/plane/fromBackend.ts";
import type { TimedMode } from "./reading.ts";

/** What is read of GET /results/summary. */
export interface RunSummary {
  metadata: Readonly<Record<string, unknown>>;
  result?: { R?: { mean?: number | null } } | undefined;
}

/** The settings as the file's header names them. */
const HEADER: Record<TimedMode, Record<string, string>> = {
  resistance: { res_auto_range: "params.auto_range", res_test_current: "params.test_current_A", res_voltage_compliance: "params.voltage_compliance_V" },
  source_v: { vsource_voltage: "params.source_voltage_V", vsource_current_compliance: "params.current_compliance_A" },
  source_i: { isource_current: "params.source_current_A", isource_voltage_compliance: "params.voltage_compliance_V" },
};

/** Null for a run that found no resistance. */
export function lastRunOf(mode: TimedMode, name: string, summary: RunSummary): LastRun | null {
  const ohms = summary.result?.R?.mean;
  const ask = askFor(mode, Object.fromEntries(Object.entries(HEADER[mode]).map(([key, inFile]) => [key, summary.metadata[inFile]])));
  return ask !== null && typeof ohms === "number" && ohms > 0 ? { name, ohms, ask } : null;
}
