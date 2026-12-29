// The size of the film, entered once.
//
// The backend keeps it twice: `fpp_geometry` with `fpp_diameter_cm` picks the
// factor the rows get Rs with, and the `fpp_sample_*` settings are the outline
// a spot is checked against. Filled in apart, they made Rs of one film the Rs
// of another: a 10 mm square entered as an outline only reads 7.6 % high. So
// the screen has one size and writes both from it, and a profile in which they
// already differ is asked about, never guessed at.
//
// The factors are tabulated for a circle and for rectangles of 1:1 to 4:1. For
// any other rectangle there is only the outline, and the rows take the film
// for an endless sheet; the backend says what that costs.

export type SampleSize =
  | { shape: "endless" }
  | { shape: "circle"; diameter: number | null }
  | { shape: "square"; side: number | null }
  /** `length` lies along x, the direction of a probe array at 0°. mm. */
  | { shape: "rectangle"; length: number | null; width: number | null };

export type Shape = SampleSize["shape"];

type Settings = Readonly<Record<string, unknown>>;

/** Every setting the one size is written to. */
export const SIZE_KEYS: readonly string[] = ["fpp_sample_shape", "fpp_sample_diameter_mm", "fpp_sample_length_mm", "fpp_sample_width_mm", "fpp_geometry", "fpp_diameter_cm"];

/** `fpp_geometry` by the length over the width. */
const TABULATED: readonly [ratio: number, name: string][] = [
  [1, "square"],
  [2, "rectangle_2"],
  [3, "rectangle_3"],
  [4, "rectangle_4"],
];

const near = (a: number, b: number): boolean => Math.abs(a - b) <= 1e-9 * Math.max(Math.abs(a), Math.abs(b));
const entered = (value: unknown): number | null => (typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null);

const rectangle = (length: number | null, width: number | null): SampleSize =>
  length !== null && width !== null && near(length, width) ? { shape: "square", side: length } : { shape: "rectangle", length, width };

/** The size the rows' factor is for. */
function correctedSize(settings: Settings): SampleSize {
  const cm = entered(settings.fpp_diameter_cm);
  if (cm === null) return { shape: "endless" };
  // 1.2 cm is 12 mm and not 12.000000000000002.
  const mm = Number((cm * 10).toPrecision(12));
  const ratio = TABULATED.find(([, name]) => name === settings.fpp_geometry)?.[0];
  return ratio === undefined ? { shape: "circle", diameter: mm } : rectangle(Number((ratio * mm).toPrecision(12)), mm);
}

/** The size the outline has; "endless" when it is left to the one above. */
function outlinedSize(settings: Settings): SampleSize {
  if (settings.fpp_sample_shape === "circle") return { shape: "circle", diameter: entered(settings.fpp_sample_diameter_mm) };
  if (settings.fpp_sample_shape === "rectangle") {
    const [length, width] = [entered(settings.fpp_sample_length_mm), entered(settings.fpp_sample_width_mm)];
    // Chosen, and its side not typed yet.
    return length === null && width === null && settings.fpp_geometry === "square" ? { shape: "square", side: null } : rectangle(length, width);
  }
  return { shape: "endless" };
}

/** The size on the screen: the outline, or what the factor is for where no
 *  outline was entered. */
export function sizeOf(settings: Settings): SampleSize {
  const outlined = outlinedSize(settings);
  return outlined.shape === "endless" ? correctedSize(settings) : outlined;
}

export interface TwoSizes {
  /** What Rs is worked out for, and what spots are placed on. */
  corrected: SampleSize;
  outlined: SampleSize;
}

/** The two sizes of a profile that has two, or null. */
export function twoSizes(settings: Settings): TwoSizes | null {
  const [corrected, outlined] = [correctedSize(settings), outlinedSize(settings)];
  if (outlined.shape === "endless" || !isComplete(outlined) || sameSize(corrected, outlined)) return null;
  // All there can be for a rectangle without a factor, and what is written.
  if (corrected.shape === "endless" && !hasFactor(outlined)) return null;
  return { corrected, outlined };
}

export function isComplete(size: SampleSize): boolean {
  switch (size.shape) {
    case "endless":
      return true;
    case "circle":
      return size.diameter !== null;
    case "square":
      return size.side !== null;
    case "rectangle":
      return size.length !== null && size.width !== null;
  }
}

function sameSize(a: SampleSize, b: SampleSize): boolean {
  const [x, y] = [extent(a), extent(b)];
  return (a.shape === "circle") === (b.shape === "circle") && x !== null && y !== null && near(x[0], y[0]) && near(x[1], y[1]);
}

/** Along x and along y, mm; null for no edges, or none entered yet. */
function extent(size: SampleSize): [number, number] | null {
  if (!isComplete(size) || size.shape === "endless") return null;
  if (size.shape === "circle") return [size.diameter!, size.diameter!];
  return size.shape === "square" ? [size.side!, size.side!] : [size.length!, size.width!];
}

const geometryOf = (length: number, width: number): string | undefined => TABULATED.find(([ratio]) => near(length, ratio * width))?.[1];

/** Whether the rows have a factor for a film of this size. */
export function hasFactor(size: SampleSize): boolean {
  if (size.shape !== "rectangle" || size.length === null || size.width === null) return true;
  return geometryOf(size.length, size.width) !== undefined;
}

/** Both sets of settings for one size, so that they cannot differ. A length
 *  not entered yet is 0, which the backend refuses to start with. */
export function settingsFor(size: SampleSize): Record<string, unknown> {
  const endless = { fpp_geometry: "circle", fpp_diameter_cm: 0 };
  // The width of the table, from the width in mm: 25.4 mm is 2.54 cm.
  const cm = (mm: number) => Number((mm / 10).toPrecision(12));
  switch (size.shape) {
    case "endless":
      return { ...endless, fpp_sample_shape: "unbounded" };
    case "circle":
      return { fpp_geometry: "circle", fpp_diameter_cm: cm(size.diameter ?? 0), fpp_sample_shape: "circle", fpp_sample_diameter_mm: size.diameter ?? 0 };
    default: {
      const [length, width] = size.shape === "square" ? [size.side, size.side] : [size.length, size.width];
      const geometry = length === null || width === null ? undefined : geometryOf(length, width);
      return {
        // The outline has no word for a square: before it has a side, this does.
        ...(geometry === undefined ? { ...endless, fpp_geometry: size.shape === "square" ? "square" : "circle" } : { fpp_geometry: geometry, fpp_diameter_cm: cm(width!) }),
        fpp_sample_shape: "rectangle",
        fpp_sample_length_mm: length ?? 0,
        fpp_sample_width_mm: width ?? 0,
      };
    }
  }
}

/** A shape chosen: its lengths are to be entered, except those that hold for
 *  it too. */
export function reshaped(size: SampleSize, shape: Shape): SampleSize {
  if (size.shape === shape) return size;
  switch (shape) {
    case "endless":
      return { shape };
    case "circle":
      return { shape, diameter: null };
    case "square":
      return { shape, side: null };
    case "rectangle":
      return { shape, length: size.shape === "square" ? size.side : null, width: null };
  }
}

const mm = (value: number | null): string => (value === null ? "?" : String(Number(value.toPrecision(6))));

/** "Ø 50 mm", "12 × 25 mm". */
export function sizeWords(size: SampleSize): string {
  switch (size.shape) {
    case "endless":
      return "no size";
    case "circle":
      return `Ø ${mm(size.diameter)} mm`;
    case "square":
      return `${mm(size.side)} × ${mm(size.side)} mm`;
    case "rectangle":
      return `${mm(size.length)} × ${mm(size.width)} mm`;
  }
}
