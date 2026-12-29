import { test } from "node:test";
import assert from "node:assert/strict";
import { basisOf } from "./stats.ts";
import { doubtsOf, endingOf, figureWords, flagsIn, measuredWith, notebookLine, settingsLine, settingWords } from "./words.ts";
import { flagText } from "../reading.ts";
import { entry, figure, spotEntry } from "./entry.fixture.ts";

test("a number stands to the digits of its uncertainty, and one without a value is a dash", () => {
  assert.deepEqual(figureWords(figure()), { number: "102.539", rest: "± 0.062 Ω" });
  assert.deepEqual(figureWords(figure({ value: 1.242e-5, u: 1.6e-8, unit: "A" })), { number: "12.420", rest: "± 0.016 µA" });
  assert.deepEqual(figureWords(figure({ value: 450, u: null, unit: "Ω/sq" })), { number: "450.00", rest: "Ω/sq" });
  assert.deepEqual(figureWords(figure({ value: null, u: null })), { number: "–", rest: "" });
  assert.deepEqual(figureWords(null), { number: "–", rest: "" });
});

test("a run that failed is flagged, one that was stopped by hand is not", () => {
  assert.deepEqual(endingOf(entry({ end_reason: "user_stop" })), { text: "Stopped", flagged: false });
  assert.deepEqual(endingOf(entry({ end_reason: "duration" })), { text: "Complete", flagged: false });
  assert.deepEqual(endingOf(entry({ end_reason: "read_error" })), { text: "Lost contact", flagged: true });
  assert.deepEqual(endingOf(entry({ state: "cut_off", end_reason: null })), { text: "Cut off", flagged: true });
  assert.deepEqual(endingOf(entry({ state: "unreadable", end_reason: null })), { text: "Not readable", flagged: true });
  // A file from before reasons were written: how it ended is not known.
  assert.deepEqual(endingOf(entry({ end_reason: null })), { text: "Ended", flagged: false });
  // A reason this version has no words for is still said, and looked at.
  assert.deepEqual(endingOf(entry({ end_reason: "door_opened" })), { text: "Door opened", flagged: true });
});

test("a film ends with the spots its value is made of", () => {
  assert.equal(endingOf(entry({ spots: [spotEntry(1), spotEntry(2), spotEntry(2, {}, false)] })).text, "2 spots");
  assert.equal(endingOf(entry({ spots: [spotEntry(1)] })).text, "1 spot");
});

test("a test goes by its own name", () => {
  assert.equal(measuredWith(entry({ test: { id: "over_time", name: "Resistance over time", version: 2 } })), "Resistance over time");
  assert.equal(measuredWith(entry()), "Resistance");
  assert.equal(measuredWith(entry({ mode: "breakdown_test" })), "breakdown test");
  assert.equal(measuredWith(entry({ mode: null })), "Not known");
});

test("a setting reads as it was typed", () => {
  const words = (value: number | string, unit = "") => settingWords({ value, unit });
  assert.deepEqual([words(0.001, "A"), words(5, "V"), words(0.001016, "m"), words(0.05, "m"), words(2e-7, "m"), words(100, "Hz"), words(0.1), words(-1, "V"), words(0, "V")], ["1 mA", "5 V", "1.016 mm", "50 mm", "200 nm", "100 Hz", "0.1", "−1 V", "0 V"]);
  assert.equal(words("auto"), "auto");
  assert.equal(
    settingsLine([
      { name: "Current", value: 0.001, unit: "A" },
      { name: "Voltage limit", value: 5, unit: "V" },
      { name: "Leads", value: "4-wire", unit: "" },
      { name: "NPLC", value: 1, unit: "" },
    ]),
    "1 mA, voltage limit 5 V, 4-wire, NPLC 1",
  );
});

test("the line for a notebook can be traced to its file", () => {
  assert.equal(
    notebookLine(entry({ settings: [{ name: "Current", value: 0.001, unit: "A" }], doubts: ["12 at the limit"] }), null),
    "wafer A3: resistance 102.539 ± 0.062 Ω (k = 1, instrument accuracy; SD 81 mΩ; n = 1260); 1 mA; 12 at the limit; 2026-12-27 14:36, Ana; 1_wafer_A3_R_1mA.csv",
  );
  assert.equal(
    notebookLine(entry({ sample: "C", mode: "four_point", figure: figure({ name: "Sheet resistance", value: 450, u: null, u_is: "", unit: "Ω/sq", sd: 10, n: 3 }), spots: [spotEntry(1), spotEntry(2), spotEntry(3)] }), null),
    "C: sheet resistance 450.00 Ω/sq (SD 10 Ω/sq; mean of 3 spots); 2026-12-27 14:36, Ana; 3 files from 1_C_4PP_1mA.csv",
  );
  assert.match(notebookLine(entry({ figure: null, doubts: ["at the limit"] }), null), /^wafer A3: resistance, no result; at the limit;/);
  // Read from the whole file, so the list does not know it.
  assert.match(notebookLine(entry({ figure: null, doubts: ["at the limit"] }), { unchanged: false }), /no result; at the limit, the file was changed after the run;/);
});

test("an uncertainty that says its own k is not called k = 1", () => {
  const checked = entry({ figure: figure({ name: "Deviation from nominal", value: 0.03, u: 0.12, unit: "%", sd: null, n: null, u_is: "k = 2 times the scatter of the mean" }) });
  assert.match(notebookLine(checked, null), /^wafer A3: deviation from nominal 0\.03 ± 0\.12 % \(k = 2 times the scatter of the mean\);/);
  assert.equal(basisOf(checked), "± k = 2 times the scatter of the mean");
});


test("a file that is not as its run wrote it is a doubt, and one without a checksum is not", () => {
  const run = { doubts: ["12 at the limit"] };
  assert.deepEqual(doubtsOf(run, { unchanged: false }), ["12 at the limit", "the file was changed after the run"]);
  assert.deepEqual([doubtsOf(run, { unchanged: true }), doubtsOf(run, { unchanged: null }), doubtsOf(run, null)], [run.doubts, run.doubts, run.doubts]);
});

test("what is flagged in a file is said by its own name", () => {
  assert.deepEqual(flagsIn({ compliance: { rows: 13, kinds: { V_COMP: 12, NEW_FLAG: 1 } } }), [`12 readings: ${flagText("V_COMP")}`, "1 reading: NEW_FLAG"]);
  assert.deepEqual([flagsIn(null), flagsIn({}), flagsIn({ compliance: { rows: 0, kinds: {} } })], [[], [], []]);
});
