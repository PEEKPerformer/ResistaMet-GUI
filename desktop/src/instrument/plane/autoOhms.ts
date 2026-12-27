// The test current of auto-ohms: the instrument takes it from the ohms range,
// and the ohms range from the sample (2400 Series User's Manual, table 4-1).

export interface OhmsRange {
  /** Full scale. The instrument stays on a range up to 105 % of it. */
  ohms: number;
  amps: number;
}

const COMMON: readonly OhmsRange[] = [
  { ohms: 20, amps: 0.1 },
  { ohms: 200, amps: 0.01 },
  { ohms: 2e3, amps: 1e-3 },
  { ohms: 20e3, amps: 100e-6 },
  { ohms: 200e3, amps: 10e-6 },
];

/** The 1 A models. */
const ONE_AMP: readonly OhmsRange[] = [...COMMON, { ohms: 2e6, amps: 1e-6 }, { ohms: 20e6, amps: 1e-6 }, { ohms: 200e6, amps: 100e-9 }];

/** The 3 A and 5 A models have a 2 ohm range, at a whole ampere. */
const THREE_AMPS: readonly OhmsRange[] = [{ ohms: 2, amps: 1 }, ...COMMON, { ohms: 2e6, amps: 10e-6 }, { ohms: 20e6, amps: 1e-6 }];

/** What auto-ohms does on a model that sources up to `maxI`. */
export function autoOhms(maxI: number): { lowest: OhmsRange; currentFor: (ohms: number) => number | null } {
  const ranges = maxI < 3 ? ONE_AMP : THREE_AMPS;
  return {
    lowest: ranges[0]!,
    currentFor: (ohms) => ranges.find((range) => ohms <= range.ohms * 1.05)?.amps ?? null,
  };
}
