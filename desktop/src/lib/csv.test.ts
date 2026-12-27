import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseResistametCsv } from "./csv.ts";
import { sweepInFile } from "./sweep/compare.ts";

const FOUR_POINT = [
  "# resistamet_format_version: 2.0",
  "# mode: four_point",
  "# started_at: 2026-09-19T19:15:34.293032",
  "# units: s,V,A,ohm,,",
  "elapsed_s,V,I,V_over_I,compliance,event",
  "0.0004,0.1,0.001,100,OK,",
  "0.0218,0.1,0.001,100,OK,",
  "# --- run completed ---",
  "# ended_at: 2026-09-19T19:15:34.914006",
  "# total_samples: 2",
  "# spot_stats.rs.mean: 453.2",
  "# spot_stats.end_reason: target_samples",
  "",
].join("\n");

test("the header, the columns and the rows are read", () => {
  const parsed = parseResistametCsv(FOUR_POINT);
  assert.equal(parsed.metadata.mode, "four_point");
  assert.equal(parsed.metadata.started_at, "2026-09-19T19:15:34.293032");
  assert.deepEqual(parsed.columns, ["elapsed_s", "V", "I", "V_over_I", "compliance", "event"]);
  assert.equal(parsed.rows, 2);
  assert.deepEqual(parsed.data.V_over_I, [100, 100]);
  assert.deepEqual(parsed.text.compliance, ["OK", "OK"]);
});

test("what the run wrote after its rows is kept, apart from the header", () => {
  const parsed = parseResistametCsv(FOUR_POINT);
  assert.deepEqual(parsed.footer, {
    ended_at: "2026-09-19T19:15:34.914006",
    total_samples: "2",
    "spot_stats.rs.mean": "453.2",
    "spot_stats.end_reason": "target_samples",
  });
  assert.equal("ended_at" in parsed.metadata, false);
});

test("a file cut off before the end block has an empty footer", () => {
  const cut = FOUR_POINT.split("\n").slice(0, 7).join("\r\n");
  const parsed = parseResistametCsv(cut);
  assert.deepEqual(parsed.footer, {});
  assert.equal(parsed.rows, 2);
});

test("Python's nan and inf cells are numbers, and an empty column is not", () => {
  const parsed = parseResistametCsv(
    ["elapsed_s,rho_ohm_cm,sigma_S_cm,compliance,event", "0.1,0,nan,OK,", "0.2,0,inf,OK,", "0.3,0,-inf,OK,", "0.4,0,12.5,OK,"].join("\n"),
  );
  assert.deepEqual(parsed.data.sigma_S_cm, [NaN, Infinity, -Infinity, 12.5]);
  assert.equal("sigma_S_cm" in parsed.text, false);
  assert.equal("event" in parsed.data, false);
  assert.deepEqual(parsed.text.event, ["", "", "", ""]);
});

/** As v1 wrote a file before December 2025 (workers.py at cc0cb7a^): the
 *  header repeated at the end, commas for separators, friendly names. */
const OLDEST = [
  "### METADATA START ###",
  "# User,Ana",
  '# Sample Name,"film 7, annealed"',
  "# Start Time (Unix),1756123200",
  "# Start Time (Human Readable),2025-08-25T08:00:00",
  "### METADATA END ###",
  "",
  "Timestamp (Unix),Elapsed Time (s),Voltage (V),Current (A),Resistance (Ohms),Compliance Status,Event",
  "1756123200,0.103,1.000000e+00,1.000000e-02,1.000000e+02,OK,",
  "1756123201,1.104,1.000000e+00,1.000000e-01,1.000000e+01,I_COMP,MARK",
  "",
  "### METADATA START ###",
  "# User,Ana",
  "# End Time (Human Readable),2025-08-25T08:00:02",
  "### METADATA END ###",
].join("\r\n");

test("the oldest files' comma-separated metadata is read whole", () => {
  const parsed = parseResistametCsv(OLDEST);
  assert.equal(parsed.metadata["Sample Name"], "film 7, annealed");
  assert.equal(parsed.metadata["Start Time (Human Readable)"], "2025-08-25T08:00:00");
  assert.equal(parsed.footer["End Time (Human Readable)"], "2025-08-25T08:00:02");
  assert.equal(parsed.rows, 2);
});

test("a key with a comma in it, as the van der Pauw labels have, is one key", () => {
  const parsed = parseResistametCsv(["elapsed_s,V_pos", "0,0.1", "# vdp_result.voltages.V_21,34: 0.1"].join("\n"));
  assert.deepEqual(parsed.footer, { "vdp_result.voltages.V_21,34": "0.1" });
});

test("whole files that version 1.13.1 wrote are read as they were", () => {
  const read = (tag: string) => parseResistametCsv(readFileSync(new URL(`../../../tests/fixtures/old_files/v1.13.1_${tag}.txt`, import.meta.url), "utf8"));
  const resistance = read("R");
  assert.equal(resistance.metadata["params.test_current_A"], "0.001");
  assert.deepEqual([resistance.data.R_ohm, resistance.footer.total_samples], [[100, 100, 100], "3"]);
  assert.equal(read("4PP").data.Rs_ohm_sq![0], 450.266);
  assert.equal(read("vdP").footer["vdp_result.voltages.V_21,34"], "0.1");
  assert.deepEqual(sweepInFile(read("DATA"))!.legs.map((leg) => leg.voltages.length), [5, 5]);
});
