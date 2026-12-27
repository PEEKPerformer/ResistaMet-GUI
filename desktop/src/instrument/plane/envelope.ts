// What a model can put out: the outline the plane is drawn inside.
//
// The data sheets state it as corners ("SOURCE/SINK LIMITS: ±21V @ ±1.05A,
// ±210V @ ±105 mA"), and the user's manual draws it as steps (figures 6-8 and
// 6-11): above 21 V a 2400 gives 105 mA, not whatever 22 W would allow. With
// the corners the outline is exact. Without them only the two maxima and the
// power are known, and the slope between is a bound, not the instrument's edge.

/** Up to `v` volts and `i` amps at once. */
export interface Corner {
  v: number;
  i: number;
}

export interface Envelope {
  model: string;
  maxV: number;
  maxI: number;
  /** Voltage ascending, current descending. */
  corners: Corner[];
  /** Watts, when the corners are not known and the power is all that ties
   *  the largest voltage to the largest current. */
  powerBound: number | null;
}

/** What the plane reads of the API's InstrumentInfo. */
export interface InstrumentLimits {
  model: string | null;
  max_source_v: number | null;
  max_source_i: number | null;
  max_power_w: number | null;
  /** The data sheet's source/sink limits, [volts, amps] each. */
  source_limits?: readonly (readonly [number, number])[] | null | undefined;
}

const positive = (x: number | null | undefined): x is number => typeof x === "number" && Number.isFinite(x) && x > 0;

/** Corners in order, without any that another one covers. */
function staircase(corners: Corner[]): Corner[] {
  const steps: Corner[] = [];
  for (const corner of [...corners].sort((a, b) => b.v - a.v || b.i - a.i)) {
    const inner = steps[0];
    if (inner === undefined || corner.i > inner.i) steps.unshift(corner);
  }
  return steps;
}

/** The model's outline, or null when the model is not known. */
export function envelopeOf(limits: InstrumentLimits | null): Envelope | null {
  if (limits === null) return null;
  const model = limits.model ?? "";
  const stated = (limits.source_limits ?? []).filter(([v, i]) => positive(v) && positive(i));
  if (stated.length > 0) {
    // The corners are limits in their own right. "Max. output power" is their
    // product rounded (2410: 22 W beside 1100 V at 21 mA), so it cuts nothing.
    const corners = staircase(stated.map(([v, i]) => ({ v, i })));
    return { model, corners, maxV: corners[corners.length - 1]!.v, maxI: corners[0]!.i, powerBound: null };
  }
  const { max_source_v: v, max_source_i: i, max_power_w: w } = limits;
  if (!positive(v) || !positive(i)) return null;
  if (!positive(w) || w >= v * i) return { model, maxV: v, maxI: i, corners: [{ v, i }], powerBound: null };
  return {
    model,
    maxV: v,
    maxI: i,
    corners: [
      { v: w / i, i },
      { v, i: w / v },
    ],
    powerBound: w,
  };
}

/** The most current the model gives at a voltage; 0 beyond its range. */
export function currentAt(envelope: Envelope, volts: number): number {
  const v = Math.abs(volts);
  if (envelope.powerBound !== null && v <= envelope.maxV) return Math.min(envelope.maxI, envelope.powerBound / v);
  return Math.max(0, ...envelope.corners.filter((corner) => v <= corner.v).map((corner) => corner.i));
}

/** The most voltage the model gives at a current; 0 beyond its range. */
export function voltageAt(envelope: Envelope, amps: number): number {
  const i = Math.abs(amps);
  if (envelope.powerBound !== null && i <= envelope.maxI) return Math.min(envelope.maxV, envelope.powerBound / i);
  return Math.max(0, ...envelope.corners.filter((corner) => i <= corner.i).map((corner) => corner.v));
}

/** Where the load line V = I x R leaves the outline: the place of `ohms` on
 *  the resistance scale that runs along it. `edge` is the side it leaves by. */
export function exitPoint(envelope: Envelope, ohms: number): Corner & { edge: "top" | "side" } {
  if (!(ohms > 0)) return { v: 0, i: envelope.maxI, edge: "top" };
  if (ohms === Infinity) return { v: envelope.maxV, i: 0, edge: "side" };
  if (envelope.powerBound !== null) {
    const top = envelope.maxI * ohms;
    const v = Math.min(envelope.maxV, top, Math.sqrt(envelope.powerBound * ohms));
    return { v, i: v / ohms, edge: v === top ? "top" : "side" };
  }
  // The outline is a union of boxes with a corner at the origin, so a line
  // from the origin leaves it once: at the furthest of the boxes' exits.
  let exit: Corner & { edge: "top" | "side" } = { v: 0, i: 0, edge: "top" };
  for (const corner of envelope.corners) {
    const top = corner.i * ohms;
    const v = Math.min(corner.v, top);
    if (v > exit.v) exit = { v, i: v / ohms, edge: v === top ? "top" : "side" };
  }
  return exit;
}

/** The outline in the first quadrant, from the current axis to the voltage
 *  axis. Straight lines join the points, on the plane's axes too: V x I =
 *  constant is a straight line where both are logarithmic. */
export function outline(envelope: Envelope): Corner[] {
  const points: Corner[] = [{ v: 0, i: envelope.maxI }];
  envelope.corners.forEach((corner, k) => {
    const next = envelope.corners[k + 1];
    points.push(corner);
    if (next !== undefined && envelope.powerBound === null) points.push({ v: corner.v, i: next.i });
  });
  points.push({ v: envelope.maxV, i: 0 });
  return points;
}
