import { test } from "node:test";
import assert from "node:assert/strict";
import { parseResistametCsv } from "./csv.ts";
import {
  columnStats,
  columnUnit,
  elapsedSeconds,
  fileCurves,
  fileOrigin,
  fileResult,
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

test("where a file came from is in its header, or in its name", () => {
  const named = "1756123200_film_7_4PP_1.00mA.csv";
  const old = fileOrigin(OLDEST, named);
  assert.deepEqual([old.sample, old.operator, old.mode], ["film 7", "Ana", "four_point"]);
  assert.equal(old.startedAt?.getTime(), new Date("2025-08-25T08:00:00").getTime());
  const bare = fileOrigin(HEADERLESS, "1766000000_wafer_R2_VSRC_1.000V.csv");
  assert.deepEqual([bare.sample, bare.operator, bare.mode], ["wafer_R2", null, "source_v"]);
  assert.equal(bare.startedAt?.getTime(), 1766000000_000);
  assert.deepEqual(fileOrigin(HEADERLESS, "copy.csv"), { sample: null, operator: null, startedAt: null, mode: null });
});

const VDP_ROWS = ["elapsed_s,geometry,group,source_high,source_low,label_pos,V_pos,label_neg,V_neg,current_A,compliance", '0.5,Geometry 1 of 4,A,2,1,"V_21,34",0.01,"V_12,34",-0.01,0.001,OK'];

test("a van der Pauw file gives its sheet resistance, its check and no guess at a resistivity", () => {
  const result = fileResult(
    read(
      "# mode: vdp",
      ...VDP_ROWS,
      "# --- run completed ---",
      "# vdp_result.sheet_resistance: 45.32",
      "# vdp_result.sheet_resistance_uncertainty: 0.12",
      "# vdp_result.rho_avg: NaN",
      "# vdp_result.thickness_cm: 0.0",
      "# vdp_result.homogeneous: true",
      "# vdp_result.asymmetry_pct: 1.4",
      "# vdp_result.current_a: 0.001",
      "# vdp_result.valid: true",
    ),
  )!;
  assert.deepEqual(result.lines, [{ label: "Sheet resistance", value: "45.32 ± 0.12 Ω/sq" }, { label: "Current", value: "1.000 mA" }]);
  assert.equal(result.verdict?.tone, "ok");
});

test("an invalid van der Pauw result is not shown as a result", () => {
  const result = fileResult(
    read("# mode: vdp", ...VDP_ROWS, "# vdp_result.sheet_resistance: NaN", "# vdp_result.valid: false", "# vdp_result.invalid_reason: leads reversed at V_21,34"),
  )!;
  assert.equal(result.lines[0]!.value, "—");
  assert.deepEqual(result.verdict, { tone: "danger", label: "Invalid result", detail: "leads reversed at V_21,34" });
});

test("a four-point file gives its spot's mean, uncertainty and count", () => {
  const result = fileResult(
    read(
      "elapsed_s,V,I,V_over_I,Rs_ohm_sq,compliance,event",
      "0,0.1,0.001,100,453.2,OK,",
      "# spot_stats.n: 48",
      "# spot_stats.n_excluded: 2",
      "# spot_stats.rs.mean: 453.21",
      "# spot_stats.rs.u_total: 0.52",
      "# spot_stats.rho.mean: ",
    ),
  )!;
  assert.deepEqual(result.lines, [
    { label: "Sheet resistance", value: "453.21 ± 0.52 Ω/sq" },
    { label: "Samples", value: "48, 2 in compliance left out" },
  ]);
});

test("a sweep file is fitted by what its header says was sourced", () => {
  const rows = ["point,V_source,I_meas,compliance", "0,0,0,OK", "1,1,0.01,OK", "2,2,0.02,OK", "3,2.1,0.02,COMP"];
  const known = fileResult(read("# params.source_function: voltage", ...rows))!;
  assert.equal(known.lines[0]!.value.split(" ")[0], "100.0");
  assert.equal(known.lines[1]!.value, "4, 1 left out of the fit");
  // No header: the points are there, the resistance would be a guess.
  assert.deepEqual(fileResult(read(...rows))!.lines, [{ label: "Points", value: "4" }]);
  assert.equal(fileCurves(read(...rows))![0]!.compliance![3], "COMP");
});

test("a run that ended on nothing has no result", () => {
  assert.equal(fileResult(HEADERLESS), null);
});

test("the statistics of a column leave out what is flagged", () => {
  // 2, 4, 4, 4, 5, 5, 7, 9: mean 5, squares 32, so SD = sqrt(32 / 7).
  const values = [2, 4, 4, 4, 5, 5, 7, 9];
  const file = read("elapsed_s,R_ohm,compliance", ...values.map((v, i) => `${i},${v},OK`), "8,1000,V_COMP");
  const stats = columnStats(fileTimeData(file)!, "R_ohm");
  assert.deepEqual({ ...stats, sd: 0 }, { n: 8, mean: 5, sd: 0, min: 2, max: 9, excluded: 1 });
  assert.ok(Math.abs(stats.sd - Math.sqrt(32 / 7)) < 1e-12);
  const steady = read("elapsed_s,R_ohm,compliance", ...Array.from({ length: 20 }, (_, i) => `${i},453.2,OK`));
  assert.equal(columnStats(fileTimeData(steady)!, "R_ohm").sd, 0);
});
