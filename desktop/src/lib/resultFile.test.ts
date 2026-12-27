import { test } from "node:test";
import assert from "node:assert/strict";
import { parseResistametCsv } from "./csv.ts";
import {
  columnUnit,
  elapsedSeconds,
  fileTimeData,
  openingTraces,
  quantityColumns,
} from "./resultFile.ts";

const read = (...lines: string[]) => parseResistametCsv(lines.join("\n"));

/** v1 until December 2025 (workers.py at cc0cb7a^). */
const OLDEST = read(
  "### METADATA START ###",
  "# User,Ana",
  "# Sample Name,film 7",
  "# Start Time (Human Readable),2025-08-25T08:00:00",
  "### METADATA END ###",
  "",
  "Timestamp (Unix),Elapsed Time (s),Voltage (V),Current (A),V/I (Ohms),Sheet Rs (Ohms/sq),Resistivity (Ohm*cm),Compliance Status,Event",
  "1756123200,0.103,1.0e-01,1.0e-03,1.0e+02,4.532e+02,4.5e-03,OK,",
  "1756123201,1.104,5.0e+00,1.0e-03,5.0e+03,2.266e+04,2.3e-01,V_COMP,MARK",
);

/** v1 from then until May 2026: today's names, no header. */
const HEADERLESS = read("elapsed_s,V_set,I_meas,R_calc,compliance,event", "0.1,1,0.01,100,OK,", "0.2,1,9.9e37,nan,I_COMP,");

test("a v1 file is plotted against elapsed seconds, not its timestamps", () => {
  assert.deepEqual(elapsedSeconds(OLDEST), [0.103, 1.104]);
  assert.deepEqual(elapsedSeconds(HEADERLESS), [0.1, 0.2]);
  assert.equal(quantityColumns(OLDEST).some((name) => /time/i.test(name)), false);
  // With nothing but timestamps, they count from the first.
  assert.deepEqual(elapsedSeconds(read("Timestamp (Unix),Resistance (Ohms)", "1756123200,100", "1756123260,101")), [0, 60]);
  assert.equal(elapsedSeconds(read("point,V_source,I_meas,compliance", "0,0,0,OK")), null);
});

test("units come from the header, then the names", () => {
  const stated = read("# units: s,V,A,Ω,Ω/□,,", "elapsed_s,V,I,V_over_I,Rs_ohm_sq,compliance,event", "0,1,1,1,1,OK,");
  assert.equal(columnUnit(stated, "Rs_ohm_sq"), "Ω/sq");
  assert.equal(columnUnit(HEADERLESS, "R_calc"), "Ω");
  assert.equal(columnUnit(OLDEST, "Sheet Rs (Ohms/sq)"), "Ω/sq");
  assert.equal(columnUnit(OLDEST, "Voltage (V)"), "V");
});

test("a file opens on what the run was for", () => {
  const opens = (file: ReturnType<typeof read>) => openingTraces(file).map((trace) => trace.key);
  assert.deepEqual(opens(OLDEST), ["Sheet Rs (Ohms/sq)", "Voltage (V)", "Current (A)"]);
  assert.deepEqual(opens(HEADERLESS), ["R_calc", "V_set", "I_meas"]);
  assert.deepEqual(opens(read("elapsed_s,TC_degC", "0,21")), ["TC_degC"]);
});

test("a file's overflow and compliance are gaps and flags, its events marks", () => {
  const data = fileTimeData(HEADERLESS)!;
  assert.deepEqual(data.values.I_meas, [0.01, NaN]);
  assert.deepEqual(data.flags, ["OK", "OVERFLOW"]);
  const old = fileTimeData(OLDEST)!;
  assert.deepEqual(old.flags, ["OK", "V_COMP"]);
  assert.deepEqual(old.marks, [{ t: 1.104, label: "MARK" }]);
});

test("a value worked out from the compliance limit is not drawn as measured", () => {
  const source = read("elapsed_s,V_set,I_meas,R_calc,compliance", "0,1,0.01,100,OK", "1,1,0.1,10,I_COMP");
  const data = fileTimeData(source)!;
  assert.deepEqual(data.values.R_calc, [100, NaN]);
  assert.deepEqual(data.values.I_meas, [0.01, 0.1]);
  assert.deepEqual(fileTimeData(OLDEST)!.values["Sheet Rs (Ohms/sq)"], [453.2, NaN]);
  // The instrument's own resistance reading is what it answered, limit or not.
  const ohms = read("elapsed_s,V_meas,I_meas,R_ohm,compliance", "0,21,0.0001,210000,V_COMP");
  assert.deepEqual(fileTimeData(ohms)!.values.R_ohm, [210000]);
});

