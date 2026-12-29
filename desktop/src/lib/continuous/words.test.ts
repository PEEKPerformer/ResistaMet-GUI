import { test } from "node:test";
import assert from "node:assert/strict";
import { askFor } from "../../instrument/plane/fromBackend.ts";
import { withLine, type LogLine } from "../logLines.ts";
import { askedWords, endNote, limitWords, readingNote, setUpNote } from "./words.ts";

/** As it reads, with ordinary spaces and minus signs. */
const plain = (text: string) => text.replace(/[\u00a0\u202f]/g, " ").replace(/\u2212/g, "-");

const RESISTANCE = { res_test_current: 1e-3, res_voltage_compliance: 5, res_measurement_type: "4-wire", res_auto_range: false, sampling_rate: 10 };
const VOLTS = { vsource_voltage: 60, vsource_current_compliance: 1e-3, vsource_duration_hours: 0, sampling_rate: 10 };

test("a run's settings in one line", () => {
  assert.deepEqual(askedWords("resistance", RESISTANCE).map(plain), ["1 mA", "limit 5 V", "4-wire", "10 Hz", "until stopped"]);
  assert.deepEqual(
    askedWords("source_v", { ...VOLTS, vsource_duration_hours: 0.25, sampling_rate: 0.1, stop_on_compliance: true }).map(plain),
    ["60 V", "limit 1 mA", "2-wire", "every 10 s", "for 15 min", "stops at the limit"],
  );
});

test("in auto range no current or limit is claimed", () => {
  assert.deepEqual(askedWords("resistance", { ...RESISTANCE, res_auto_range: true }).map(plain), ["auto range", "4-wire", "10 Hz", "until stopped"]);
});

const at = (compliance: string, values = {}) => ({ values, compliance, count: 1260 });
const said = (mode: "resistance" | "source_v" | "source_i", settings: Record<string, unknown>, flag: string) => {
  const words = limitWords(mode, askFor(mode, settings), at(flag));
  return words && plain(`${words.title}: ${words.meaning}`);
};

test("a limit says what it is and what is left to know of the sample", () => {
  assert.equal(said("resistance", RESISTANCE, "V_COMP"), "The 5 V limit is holding the output: The sample is over 5 kΩ, or a lead is open. Rows are flagged.");
  assert.equal(said("source_v", VOLTS, "I_COMP"), "The 1 mA limit is holding the output: The sample is under 60 kΩ, with less than 60 V on it. Rows are flagged.");
  assert.equal(
    said("resistance", { ...RESISTANCE, res_auto_range: true }, "V_COMP"),
    "The instrument's own limit is holding the output: The sample is past the top range, or a lead is open. Rows are flagged.",
  );
  assert.equal(said("resistance", RESISTANCE, "OK"), null);
});

const note = (over: Partial<Parameters<typeof readingNote>[0]>) =>
  plain(readingNote({ mode: "resistance", sample: at("OK"), paused: false, gap: false, staleS: null, settings: RESISTANCE, ...over }));

test("past the range of a resistance the lead is named, elsewhere nothing is guessed", () => {
  const over = { values: {}, compliance: "OVERRANGE" } as unknown as Parameters<typeof limitWords>[2];
  assert.match(limitWords("resistance", null, over)!.meaning, /^Too high a resistance to read, or a lead is open\./);
  assert.equal(limitWords("source_v", null, over)!.meaning, "Rows are flagged.");
});

test("the big number says which reading it is, and what it is less", () => {
  assert.equal(note({}), "reading 1 260");
  assert.equal(note({ paused: true }), "last reading before the pause");
  assert.equal(note({ paused: true, staleS: 14.4 }), "last reading, 0:14 ago");
  assert.equal(note({ gap: true, sample: at("V_COMP") }), "reading ≥ 1 260, at the limit");
  assert.equal(note({ sample: at("RANGE_COMP") }), "reading 1 260, held by the measurement range");
  assert.equal(note({ sample: at("NO_STATUS") }), "reading 1 260, status not read");
  const nulled = { ...RESISTANCE, res_cable_null: 0.183 };
  assert.equal(note({ settings: { ...nulled, res_measurement_type: "2-wire" } }), "reading 1 260, less 183 mΩ cable null");
  assert.equal(note({ settings: nulled }), "reading 1 260");       // 4-wire
});

test("a current that cannot be told from zero is not passed off as one", () => {
  const lifted = at("OK", { current: 1e-10, current_unc: 3e-10 });
  assert.equal(note({ mode: "source_v", sample: lifted, settings: VOLTS }), "reading 1 260, within its uncertainty, lead open?");
});

const T = 1_800_000_000;
const log = (...codes: string[]): LogLine[] =>
  codes.reduce<LogLine[]>((lines, code, i) => withLine(lines, { seq: i, t: T, level: "info", code, message: code }), []);

test("before the first reading the display says what is being waited for", () => {
  assert.equal(setUpNote(log("connecting"), 0.2, T * 1000), "connecting");
  assert.equal(setUpNote(log("connecting", "connected", "filter", "file_opened", "starting", "settling"), 0.2, T * 1000).replace(/\s/g, " "), "settling 0.2 s");
  assert.equal(setUpNote(log("starting", "settling"), 8, (T + 2.5) * 1000).replace(/\s/g, " "), "settling, 6 s left");
});

test("the last run's log is not taken for this one's", () => {
  assert.equal(setUpNote(log("starting", "settling", "output_off", "completed", "cleanup"), 5, T * 1000), "starting");
});

test("a run that ended says how, and after what time", () => {
  assert.equal(endNote({ reason: "user_stop", durationS: 251 }), "Stopped after 4:11");
  assert.equal(endNote({ reason: "compliance_stop", durationS: 3 }), "Stopped at the limit after 0:03");
  assert.equal(endNote({ reason: "target_samples", durationS: 9 }), "Done after 0:09");
  assert.equal(endNote({ reason: "write_error", durationS: null }), "Ended: write error");
});
