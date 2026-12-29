// A thickness in the unit people think in: a film in nm, a wafer in µm, a
// slab in mm. The settings hold it in cm, and 0 means it was not given. Pure.

type LengthUnit = "nm" | "µm" | "mm";

const PER_CM: Record<LengthUnit, number> = { nm: 1e7, µm: 1e4, mm: 10 };

/** The settings that hold one, and how many of each one's unit a cm is. */
export const THICKNESS: Readonly<Record<string, number>> = { fpp_thickness_um: 1e4, vdp_thickness_cm: 1 };

/** The unit a thickness is shown in; a film's where there is none yet. */
export function lengthUnit(cm: number): LengthUnit {
  if (!(cm >= 1e-4)) return "nm";
  return cm < 0.1 ? "µm" : "mm";
}

/** One of them is typed with the first number. */
export const THICKNESS_UNITS = ["nm", "µm"] as const;

/** Twelve figures: 150 nm is stored as 1.5e-5 cm, not 1.4999999999999999e-5. */
export const exact = (value: number): number => Number(value.toPrecision(12));

export const fromCm = (cm: number, unit: LengthUnit): number => exact(cm * PER_CM[unit]);
export const toCm = (value: number, unit: LengthUnit): number => exact(value / PER_CM[unit]);

/** "150 nm", "525 µm". */
export function thicknessText(cm: number): string {
  const unit = lengthUnit(cm);
  return `${Number(fromCm(cm, unit).toPrecision(4))} ${unit}`;
}
