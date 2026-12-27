// One scale for the samples of a day, so that their dots can be compared.

export interface Sample {
  value: number;
  u?: number | null | undefined;
}

export interface SampleScale {
  /** The values at the two ends, round numbers. */
  ends: [number, number];
  /** Logarithmic, because the samples span decades. */
  log: boolean;
  /** Where a value stands between the ends, 0 to 1. */
  place: (value: number) => number;
}

/** Beyond this ratio a linear scale would press all but the largest against
 *  its end. */
const DECADES = 20;

/** A scale that holds every sample with its ± u, or null without samples. */
export function sampleScale(samples: readonly Sample[]): SampleScale | null {
  if (samples.length === 0) return null;
  const low = Math.min(...samples.map(({ value, u }) => value - (u ?? 0)));
  const high = Math.max(...samples.map(({ value, u }) => value + (u ?? 0)));

  const smallest = Math.min(...samples.map(({ value }) => value));
  if (smallest > 0 && high / smallest > DECADES) {
    // A ± u that reaches zero has no place on a log scale; its bar is cut.
    const from = Math.floor(Math.log10(low > 0 ? low : smallest));
    const to = Math.ceil(Math.log10(high));
    return {
      ends: [10 ** from, 10 ** to],
      log: true,
      place: (value) => within(value > 0 ? (Math.log10(value) - from) / (to - from) : 0),
    };
  }

  // Samples that agree, or a single one, still need a width: a hundredth of
  // the value shows them as equal.
  const width = Math.max(high - low, Math.abs(high) / 100) || 1;
  const step = roundStep(width / 4);
  const middle = (low + high) / 2;
  const from = Math.floor(Math.min(low, middle - width / 2) / step);
  const to = Math.ceil(Math.max(high, middle + width / 2) / step);
  return { ends: [from * step, to * step], log: false, place: (value) => within((value / step - from) / (to - from)) };
}

/** 1, 2 or 5 times a power of ten, not below `least`. */
function roundStep(least: number): number {
  const power = 10 ** Math.floor(Math.log10(least));
  return ([1, 2, 5].find((figure) => figure * power >= least) ?? 10) * power;
}

const within = (at: number): number => Math.min(1, Math.max(0, at));
