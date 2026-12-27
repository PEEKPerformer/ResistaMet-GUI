// What is written on the plane, and where it finds room.

import { decadeExponents, LINEAR_I, LINEAR_V } from "./axis.ts";
import type { Envelope } from "./envelope.ts";
import type { Ask } from "./operating.ts";
import {
  CHARACTER,
  LABEL_SIZE,
  placed,
  px,
  scaleExponents,
  scaleLabel,
  type Box,
  type Frame,
  type Label,
  type Rect,
} from "./planeGeometry.ts";
import { limitText, setting, sourceText } from "./planeWords.ts";

const UNDER = LABEL_SIZE * 1.2;

/** Every thousandth on both axes. `full` adds the voltages left of zero and
 *  the edge of the hazard zone, which goes before any decade it crowds. */
export function axisLabels(
  frame: Frame,
  envelope: Envelope,
  full: boolean,
  hazardV: number,
  bounds: Rect,
): { volts: Label[]; amps: Label[] } {
  const thousands = (linear: number, max: number): number[] => decadeExponents(linear, max).filter((e) => e % 3 === 0);
  const signs = full ? ([1, -1] as const) : ([1] as const);
  const volt = (value: number, shift: number, anchor: Label["anchor"]): Label => ({
    text: setting(value, "V"),
    x: px(frame.x(value) + shift),
    y: px(frame.cy + UNDER),
    anchor,
  });
  const zone = full && hazardV > 0 && hazardV < envelope.maxV;
  const volts = [
    ...(zone ? signs.map((sign) => volt(sign * hazardV, sign * -6, sign > 0 ? "end" : "start")) : []),
    ...thousands(LINEAR_V, envelope.maxV).flatMap((e) => signs.map((sign) => volt(sign * 10 ** e, 0, "middle"))),
  ];
  const amps = thousands(LINEAR_I, envelope.maxI).map((e): Label => ({
    text: setting(10 ** e, "A"),
    x: px(frame.cx - 7),
    y: px(frame.y(10 ** e) + LABEL_SIZE * 0.3),
    anchor: "end",
  }));
  return { volts: placed(volts, bounds), amps };
}

/** The decades of the resistance scale that fit along the outline: all of them
 *  on a large plane, thousands on a small one. */
export function resistanceLabels(frame: Frame, envelope: Envelope, large: boolean, bounds: Rect): Label[] {
  const exponents = scaleExponents(envelope).filter((e) => large || e % 3 === 0);
  return placed(
    exponents.map((e) => scaleLabel(frame, envelope, 10 ** e, setting(10 ** e, "\u03a9"), 8)),
    bounds,
  );
}

/** "source 1 mA" along the box's current side and "limit 5 V" at its voltage
 *  side, or the other way round. Both keep their place while the point moves:
 *  the first starts at the axis, where only a few microvolts would reach it. */
export function boxLabels(frame: Frame, ask: Ask, box: Box): { amps: Label; volts: Label } {
  const source = `source ${sourceText(ask)}`;
  const limit = `limit ${limitText(ask) ?? "not known"}`;
  const [ampsText, voltsText] = ask.source === "current" ? [source, limit] : [limit, source];
  const { sign } = box;
  // An ask beyond the model reaches over the edge, where the scale is written.
  const side = Math.max(frame.left, Math.min(frame.right, frame.x(box.corner.v)));
  const lid = frame.y(box.corner.i);
  const [across, deep] = [Math.abs(side - frame.cx), Math.abs(lid - frame.cy)];
  const [near, far] = sign > 0 ? (["start", "end"] as const) : (["end", "start"] as const);

  // Under the lid instead of over it where the plane's own edge is close.
  const crowded = sign > 0 ? lid < frame.top + 30 : lid > frame.bottom - 30;
  const above = lid - 8;
  const below = lid + UNDER;
  const amps: Label = {
    text: ampsText,
    x: px(frame.cx + sign * 9),
    y: px(crowded === sign > 0 ? below : above),
    anchor: near,
  };

  const width = (text: string): number => text.length * LABEL_SIZE * CHARACTER;
  const beside: Label = { text: voltsText, x: px(side + sign * 15), y: px(frame.cy - 9), anchor: near };
  if (across < width(voltsText) + 24) return { amps, volts: beside };
  const inside: Label = { ...beside, x: px(side - sign * 9), anchor: far };
  // Left of zero the first line under the axis is the voltage scale's.
  if (deep > 3.2 * LABEL_SIZE)
    return { amps, volts: { ...inside, y: px(sign > 0 ? frame.cy - 9 : frame.cy + 2 * UNDER) } };
  // Too flat to write in: both on the line that the first one is on.
  return { amps, volts: across > width(voltsText) + width(ampsText) + 36 ? { ...inside, y: amps.y } : beside };
}
