import { test } from "node:test";
import assert from "node:assert/strict";
import { cancelled, entered, followed, idle, left, typed, type NumberField } from "./numberEdit.ts";

const AMPS: NumberField = { unit: "A", min: -3, max: 3 };
const VOLTS: NumberField = { unit: "V" };

/** A person clicks into a field showing `value`, replaces its text, leaves. */
function retype(value: number | null, text: string, field: NumberField) {
  return left(typed(entered(idle(value, field), value), text), value, field);
}

/** The value a visit stores, or why it was refused. */
function outcome(value: number | null, text: string, field: NumberField): number | null | string | undefined {
  const { edit, commit } = retype(value, text, field);
  return edit.refused ?? commit;
}

test("the number being edited stays in the unit that was on show", () => {
  const edit = entered(idle(1e-3, AMPS), 1e-3);
  assert.equal(edit.text, "1");
  assert.equal(edit.unit, "mA");
  assert.equal(outcome(1e-3, "2", AMPS), 2e-3);
  assert.equal(outcome(1e-3, "0.5", AMPS), 5e-4);
  assert.equal(outcome(-2.5e-7, "-300", AMPS), -3e-7);
  assert.equal(outcome(0.5, "20", VOLTS), 0.02); // 500.0 mV on show
  assert.equal(outcome(5, "20", VOLTS), 20);
});

test("a unit that is typed is the unit that counts", () => {
  assert.equal(outcome(1e-3, "2 A", AMPS), 2);
  assert.equal(outcome(1e-3, "2A", AMPS), 2);
  assert.equal(outcome(1e-3, "1e-3 A", AMPS), 1e-3);
  assert.equal(outcome(1e-3, "500 nA", AMPS), 5e-7);
  assert.equal(outcome(1, "2 mA", AMPS), 2e-3);
  for (const micro of ["2u", "2 uA", "2µA", "2 μA"]) assert.equal(outcome(1e-3, micro, AMPS), 2e-6, micro);
});

test("the unit beside the field is hidden once the text names its own", () => {
  const edit = entered(idle(1e-3, AMPS), 1e-3);
  assert.equal(typed(edit, "2").unit, "mA");
  assert.equal(typed(edit, "2 A").unit, "");
  assert.equal(typed(edit, "2u").unit, "");
  assert.equal(typed(edit, "").unit, "mA");
});

test("a first thickness is typed with its unit, and the next one follows it", () => {
  const FILM: NumberField = { unit: "nm", min: 0, nullable: true, ask: ["nm", "µm"] };
  assert.equal(typed(entered(idle(null, FILM), null), "150").unit, "", "no unit stands beside it that nobody chose");
  assert.equal(outcome(null, "150", FILM), "Add the unit: 150 nm or 150 µm");
  assert.equal(outcome(null, "150 nm", FILM), 150);
  assert.equal(outcome(null, "0.15 um", FILM), 150);
  assert.equal(outcome(150, "200", FILM), 200);
  assert.equal(outcome(150, "", FILM), null);
});

test("an exponent without a unit beside a prefixed one is refused: 1e-3 is 1 mA to one reader and 1 µA to another", () => {
  const refusal = outcome(1e-3, "1e-3", AMPS);
  assert.equal(refusal, "Add the unit: 1e-3 A or 1e-3 mA");
  // With no prefix on show there is one reading.
  assert.equal(outcome(1, "1e-3", AMPS), 1e-3);
  assert.equal(outcome(0.1016, "1e-1", { unit: "cm" }), 0.1);
});

test("a number stays in the unit it was typed in, and so does the next one", () => {
  // Visits one after the other, the stored value coming back after each.
  const visits = (value: number, texts: string[], field: NumberField) =>
    texts.reduce(
      ({ edit, value }, text) => {
        const { edit: next, commit } = left(typed(entered(edit, value), text), value, field);
        return { edit: followed(next, commit ?? value, field), value: commit ?? value };
      },
      { edit: idle(value, field), value },
    );
  const show = ({ edit }: { edit: { text: string; unit: string } }) => `${edit.text} ${edit.unit}`;
  assert.equal(show(visits(1, ["0.5"], VOLTS)), "0.5 V");
  assert.equal(visits(1, ["0.5", "2"], VOLTS).value, 2);
  assert.equal(show(visits(1, ["0.0015"], VOLTS)), "0.0015 V");
  assert.equal(show(visits(999e-6, ["1000"], AMPS)), "1000 µA");
  assert.equal(visits(999e-6, ["1000", "2"], AMPS).value, 2e-6);
  // The unit that was typed is the one on show from then on.
  assert.equal(show(visits(1e-3, ["0.5 A"], AMPS)), "0.5 A");
  assert.equal(visits(1e-3, ["0.5 A", "2"], AMPS).value, 2);
  assert.equal(show(visits(1e-3, ["1500u"], AMPS)), "1500 µA");
  // Looked at, or edited and dropped, it is still the same.
  const half = visits(1, ["0.5"], VOLTS).edit;
  assert.equal(show({ edit: left(entered(half, 0.5), 0.5, VOLTS).edit }), "0.5 V");
  assert.equal(show({ edit: cancelled(typed(entered(half, 0.5), "7"), 0.5, VOLTS) }), "0.5 V");
  // A value that comes from elsewhere brings its own.
  assert.equal(show({ edit: followed(half, 2e-3, VOLTS) }), "2.000 mV");
});

test("what is edited is the value, not its rounding", () => {
  // 0.99996 mA rounds to 1.000 on show; what is edited is the value.
  const near = idle(0.99996e-3, AMPS);
  assert.equal(Number(near.text), 1);
  assert.equal(near.unit, "mA");
  const editing = entered(near, 0.99996e-3);
  assert.equal(`${editing.text} ${editing.unit}`, "0.99996 mA");
});

test("a field set to zero keeps its unit, so the next number is not a thousand times larger", () => {
  const { edit, commit } = retype(1e-3, "0", AMPS);
  assert.equal(commit, 0);
  assert.equal(`${edit.text} ${edit.unit}`, "0 mA");
  const again = left(typed(entered(edit, 0), "2"), 0, AMPS);
  assert.equal(again.commit, 2e-3);
  // Opened at zero, the scale comes from the field it belongs with.
  const start = idle(0, { ...AMPS, zeroLike: 1e-3 });
  assert.equal(`${start.text} ${start.unit}`, "0 mA");
  assert.equal(idle(0, AMPS).unit, "A");
  // The scale may arrive after the field: the profile loads late.
  assert.equal(followed(idle(0, AMPS), 0, { ...AMPS, zeroLike: 1e-3 }).unit, "mA");
  // Volts now, amps before: the old prefix says nothing about the new unit.
  assert.equal(followed(edit, 0, VOLTS).unit, "V");
});

test("looking at a field is not editing it, however many digits it hides", () => {
  const value = 1.23456789012e-3;
  const shown = idle(value, AMPS);
  assert.equal(shown.text, "1.235");
  const open = entered(shown, value);
  assert.equal(open.text, "1.23456789");
  assert.equal(left(open, value, AMPS).commit, undefined);
});

test("the text offered for editing reads back as the value", () => {
  for (const value of [1e-4, 3e-7, 2.5e-9, 7e-13, 0.3, 2.999, -1e-6, 0.1 + 0.2, 1.05e-3]) {
    const open = entered(idle(value, AMPS), value);
    // Touched and put back: the same text, but an edit.
    const { commit } = left(typed(typed(open, "x"), `${open.text} ${open.unit}`), value, AMPS);
    assert.equal(commit, Number(value.toPrecision(10)), String(value));
  }
});

test("a value arriving from outside does not change the unit under a number being typed", () => {
  const typing = typed(entered(idle(1e-3, AMPS), 1e-3), "2");
  const after = followed(typing, 10e-6, AMPS);
  assert.equal(after.text, "2");
  assert.equal(after.unit, "mA");
  assert.equal(left(after, 10e-6, AMPS).commit, 2e-3);
  // Nothing typed yet: the field follows.
  const open = followed(entered(idle(1e-3, AMPS), 1e-3), 10e-6, AMPS);
  assert.equal(`${open.text} ${open.unit}`, "10 µA");
});

test("refused text stays on show in its unit, and a correction is read in the same one", () => {
  const { edit, commit } = retype(1e-3, "5000", AMPS); // 5 A
  assert.equal(commit, undefined);
  assert.equal(edit.refused, "Above 3.000 A");
  assert.equal(`${edit.text} ${edit.unit}`, "5000 mA");
  const back = entered(edit, 1e-3);
  assert.equal(back.text, "5000");
  const corrected = left(typed(back, "50"), 1e-3, AMPS);
  assert.equal(corrected.commit, 0.05);
  assert.equal(corrected.edit.refused, null);
  // Left again uncorrected, it is still refused.
  assert.equal(left(back, 1e-3, AMPS).edit.refused, "Above 3.000 A");
});

test("text that is not a number in the field's unit is refused", () => {
  for (const wrong of ["abc", "1,234.5", "2 V", "2 mV", "2 a", "2U", "--2", "2 3"]) {
    assert.equal(outcome(1e-3, wrong, AMPS), "Not a number in A", wrong);
  }
  assert.equal(outcome(1, "abc", {}), "Not a number");
});

test("a decimal comma is named, in the unit it was typed in", () => {
  assert.equal(outcome(1e-3, "0,001", AMPS), "Use a point: 0.001");
  assert.equal(outcome(1e-3, "1,5 A", AMPS), "Use a point: 1.5 A");
});

test("a minus copied from a readout is a minus", () => {
  assert.equal(outcome(1e-3, "−2", AMPS), -2e-3);
  assert.equal(outcome(1, "−2e−3", AMPS), -2e-3);
});

test("Escape puts the value back, refused text or not", () => {
  const typing = typed(entered(idle(1e-3, AMPS), 1e-3), "2");
  assert.equal(cancelled(typing, 1e-3, AMPS).text, "1.000");
  const refused = retype(1e-3, "abc", AMPS).edit;
  const after = cancelled(entered(refused, 1e-3), 1e-3, AMPS);
  assert.equal(after.refused, null);
  assert.equal(left(after, 1e-3, AMPS).commit, undefined);
});

test("an emptied field means no value where that is allowed, and the old value where it is not", () => {
  assert.equal(outcome(25, "", { unit: "°C", nullable: true }), null);
  const { edit, commit } = retype(1e-3, " ", AMPS);
  assert.equal(commit, undefined);
  assert.equal(edit.text, "1.000");
  assert.equal(outcome(null, "2", { unit: "A", nullable: true }), 2); // empty, with A beside it
});

test("a quantity without a unit has no prefixes: 0.1 power-line cycles is not 100 m", () => {
  const nplc: NumberField = { min: 0.01, max: 10 };
  const shown = idle(0.1, nplc);
  assert.equal(`${shown.text}${shown.unit}`, "0.1");
  assert.equal(outcome(0.1, "1", nplc), 1);
  assert.equal(outcome(0.1, "100m", nplc), "Not a number");
  assert.equal(outcome(0.1, "0.001", nplc), "Below 0.01");
});

test("percent, degrees and hours are typed at face value", () => {
  assert.equal(outcome(1, "2", { unit: "%" }), 2);
  assert.equal(outcome(1, "2.5 %", { unit: "%" }), 2.5);
  assert.equal(outcome(0.001, "2", { unit: "h" }), 2);
  assert.equal(outcome(0.5, "2m", { unit: "h" }), "Not a number in h");
});

test("a length may be typed in another metric unit", () => {
  const um: NumberField = { unit: "µm" };
  assert.equal(outcome(0, "500 nm", um), 0.5);
  assert.equal(outcome(0, "0.5 mm", um), 500);
  assert.equal(outcome(500, "300", um), 300);
  const cm: NumberField = { unit: "cm" };
  assert.equal(outcome(0.05, "500 nm", cm), 5e-5);
  assert.equal(outcome(0.05, "525 um", cm), 0.0525);
  assert.equal(outcome(0.05, "1 mm", cm), 0.1);
  // Metres or milli: neither is likely enough to guess.
  assert.equal(outcome(0.05, "5m", cm), "Not a number in cm");
});

test("a count takes whole numbers only, and can be cleared to type another", () => {
  const count: NumberField = { integer: true, min: 1, max: 100 };
  assert.equal(idle(10, count).text, "10");
  const cleared = typed(entered(idle(10, count), 10), "");
  assert.equal(cleared.text, "");
  assert.equal(left(typed(cleared, "25"), 10, count).commit, 25);
  assert.equal(left(cleared, 10, count).edit.text, "10");
  assert.equal(outcome(10, "2.5", count), "Whole numbers only");
  assert.equal(outcome(10, "2k", count), "Not a number");
  assert.equal(outcome(10, "101", count), "Above 100");
});

test("a bound above zero is said in words", () => {
  assert.equal(outcome(1, "0", { unit: "Hz", min: Number.EPSILON }), "Must be above 0");
  assert.equal(outcome(1, "-1", { unit: "A", min: 0 }), "Below 0 A");
});
