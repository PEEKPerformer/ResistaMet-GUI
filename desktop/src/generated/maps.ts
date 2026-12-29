/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * A decision about a spot that has been measured (``PATCH /maps/{id}``).
 *
 * ``file`` is the run that stands for the spot, as the map names it, so a
 * client that has not heard of a newer run cannot decide about that one.
 * ``exclude`` leaves the spot out of the map's mean and needs a reason;
 * ``restore`` takes that back. ``rename`` and ``move`` correct what was
 * entered; the readings and Rs stay as they are in every case. ``use`` names
 * a run that does not stand for its spot, and makes it.
 */
export interface MapEditRequest {
  action: "exclude" | "restore" | "rename" | "move" | "use";
  file: string;
  label?: string | null;
  reason?: string | null;
  x_mm?: number | null;
  y_mm?: number | null;
}

/**
 * A map in a list, to find an earlier one by. ``last_at`` is when its
 * newest spot was measured, ``spots`` counts them and ``excluded`` those of
 * them left out of ``rs``.
 */
export interface MapEntry {
  excluded?: number;
  last_at?: string | null;
  map_id: string;
  rs: InterSpotStats;
  sample?: string | null;
  spots?: number;
}
/**
 * The spread of one quantity between the spots of a map.
 *
 * Over the spots' means, each spot counting once. ``sd`` is the sample
 * standard deviation and needs two spots; ``rsd_pct`` is ``sd / |mean|``.
 * They describe the film; ``u`` is one standard uncertainty of ``mean``
 * (``uncertainty_of_the_mean``).
 */
export interface InterSpotStats {
  mean?: number | null;
  n: number;
  rsd_pct?: number | null;
  sd?: number | null;
  u?: number | null;
}

/**
 * A map: its spots in index order and the spread between them.
 *
 * The spread is over the spots that are not ``excluded``. ``edits`` is every
 * decision people made about them, oldest first. ``differs`` names the
 * settings that decide Rs or rho and were not the same for all of the spots
 * that count, so that their spread is not only the film's. ``edits_unread``
 * says why the decisions could not be read, and then nothing is left out: do
 * not take the mean for the one somebody settled on.
 */
export interface SpotMap {
  differs?: string[];
  edits?: MapEdit[];
  edits_unread?: string | null;
  image?: MapImage | null;
  map_id: string;
  rho: InterSpotStats;
  rs: InterSpotStats;
  sample?: string | null;
  sigma: InterSpotStats;
  skipped?: SkippedRun[];
  spots?: MapSpot[];
}
/**
 * One decision about a spot, as it was made.
 */
export interface MapEdit {
  action: "exclude" | "restore" | "rename" | "move" | "use";
  at: string;
  by: string;
  file: string;
  label?: string | null;
  reason?: string | null;
  x_mm?: number | null;
  y_mm?: number | null;
}
/**
 * The photograph kept beside a map's runs.
 *
 * ``sha256`` and ``bytes`` are those of the file as it is on disk now.
 * ``registration`` is absent until a client has stored one, and when the
 * stored one was fitted to a different image than the file holds.
 */
export interface MapImage {
  bytes: number;
  file: string;
  registration?: MapImageRegistration | null;
  sha256: string;
}
/**
 * Where a map's photograph sits on the sample: numbers, never pixels.
 *
 * The image's centre is at (``centre_x_mm``, ``centre_y_mm``) in sample
 * coordinates (millimetres from the sample's centre, y up), one image pixel
 * is ``mm_per_px`` wide, and the image is turned ``rotation_deg``
 * anticlockwise as seen on the sample. ``sha256`` names the image the
 * numbers were fitted to, so they cannot end up beside another picture.
 * ``calibrated`` says the scale is real -- fitted to the outline or set from
 * two points -- rather than the placeholder a fresh image starts with.
 */
export interface MapImageRegistration {
  calibrated?: boolean;
  calibration?: TwoPointCalibration | null;
  centre_x_mm: number;
  centre_y_mm: number;
  image_height_px: number;
  image_width_px: number;
  mm_per_px: number;
  rotation_deg: number;
  sha256: string;
}
/**
 * Two image points a known distance apart: the scale of a photograph of
 * a sample that has no outline to fit. Pixel coordinates of the image as it
 * was taken, x to the right and y down, origin at its top-left corner.
 */
export interface TwoPointCalibration {
  distance_mm: number;
  x1_px: number;
  x2_px: number;
  y1_px: number;
  y2_px: number;
}
/**
 * A run that names this map and is not used.
 *
 * ``index`` is the spot it was measured as, when a person may choose it for
 * that spot (the edit ``use``). Without it the run has no result to use.
 */
export interface SkippedRun {
  file: string;
  index?: number | null;
  reason: string;
}
/**
 * One spot of a map: the run that stands for that index.
 *
 * ``label``, the position and what it costs are with any later correction;
 * the run's file keeps what was entered when it was measured.
 */
export interface MapSpot {
  angle_deg?: number | null;
  edge_clearance_s?: number | null;
  excluded?: SpotExclusion | null;
  file: string;
  from_mean?: number | null;
  index: number;
  label: string;
  relative_error?: number | null;
  relative_error_rows?: number | null;
  sample?: string | null;
  settings?: SpotSettings;
  started_at?: string | null;
  stats: SpotStats;
  superseded?: string[];
  x_mm?: number | null;
  y_mm?: number | null;
}
/**
 * Why a spot does not count, who said so and when.
 */
export interface SpotExclusion {
  at: string;
  by: string;
  reason: string;
}
/**
 * What a spot was measured with, from its file's header: the drive, and
 * everything that decided how its rows got Rs and rho. Absent where it had no
 * part in them (K on ``method`` f84, a size on legacy) or the header does not
 * say.
 */
export interface SpotSettings {
  alpha?: number | null;
  delta_mode?: boolean | null;
  diameter_cm?: number | null;
  dopant_type?: string | null;
  geometry?: string | null;
  k_factor?: number | null;
  method?: string | null;
  model?: string | null;
  nplc?: number | null;
  probe_spacing_cm?: number | null;
  source_current_a?: number | null;
  temperature_c?: number | null;
  thickness_um?: number | null;
  voltage_compliance_v?: number | null;
}
/**
 * The statistics block of a four-point run, as its file footer has it.
 *
 * ``n`` samples entered the statistics; ``n_excluded`` were flagged and left
 * out: held by a limit, so that they record a bound rather than a
 * measurement, or not known to be what the run asked for.
 */
export interface SpotStats {
  directions_differ?: number | null;
  end_reason?: string | null;
  invalid_reason?: string | null;
  n: number;
  n_excluded?: number;
  rho: QuantityStats;
  rs: QuantityStats;
  sigma: QuantityStats;
}
/**
 * One quantity over a run's readings (``session.run_statistics``).
 *
 * ``n`` counts the finite values. Every other field is null on the wire when
 * it does not exist: all of them with no finite value, ``sd`` and
 * ``rsd_pct`` with fewer than two, ``drift`` with fewer than three.
 * ``drift`` is the change from the first reading to the last along the
 * least-squares line against time, ``u_drift`` its standard error.
 */
export interface QuantityStats {
  drift?: number | null;
  max?: number | null;
  mean?: number | null;
  min?: number | null;
  n: number;
  rsd_pct?: number | null;
  sd?: number | null;
  u_drift?: number | null;
  u_inst?: number | null;
  u_stat?: number | null;
  u_total?: number | null;
}

/**
 * What a four-point run with these settings would record about a spot.
 *
 * ``geometry_factor`` is the closed-form lateral factor with the probe at
 * the centre of ``sample``, pointing along ``angle_deg``: pi / ln 2 for an
 * unbounded sheet, absent when the probe does not fit on the sample.
 * ``factor_rows`` is the lateral factor the run's rows would apply (the
 * table look-up or K*alpha, thickness term divided out), absent when the
 * rows have no finite Rs. ``correction`` says how the rows get there.
 * ``centre_error`` is what comes of the two not being the same: how far Rs is
 * off, as a fraction, with the probe at the centre of ``sample``. It is
 * nothing when the rows are corrected for that sample, and 7.6 % on a 10 mm
 * square taken for an endless sheet.
 *
 * The rest describes the spot's position and is absent -- ``checked`` false
 * -- when no spot was given, the spot has no position or the sample no
 * edges. The values are the ones the file header's ``spot`` block and the
 * ``geometry_warning`` event carry; the errors are fractions.
 */
export interface SpotPreflight {
  angle_deg: number;
  centre_error?: number | null;
  checked?: boolean;
  compared_with?: ("rows" | "centre") | null;
  correction: AppliedCorrection;
  edge_clearance_s?: number | null;
  edge_warn_pct: number;
  factor_centre?: number | null;
  factor_here?: number | null;
  factor_rows?: number | null;
  geometry_factor?: number | null;
  message?: string | null;
  near_edge?: boolean;
  off_sample?: boolean;
  relative_error?: number | null;
  relative_error_rows?: number | null;
  sample: SampleGeometry;
  spacing_mm: number;
}
/**
 * How a run's rows get Rs and rho from V and I, in terms a person can check.
 *
 * ``Rs = factor x V/I``, with everything the rows apply in ``factor``; it is
 * absent when they have no finite Rs. ``method`` is the file header's
 * ``params.method``: ``f84`` as soon as one of ``f84_inputs`` is set,
 * otherwise ``legacy``, where ``factor`` is ``k_factor`` x ``alpha`` (alpha
 * absent when ``fpp_model`` has none in Rs).
 *
 * ``thickness_ratio`` is t/s, absent without a thickness.
 * ``thickness_term`` is the F(t/s) the rows apply, absent when they apply
 * none. ``thickness_error`` is what that costs, a fraction of Rs and rho:
 * present when t/s is 0.4 or more, where F84 X1.3 stops calling the term 1,
 * and the rows leave it out.
 *
 * ``rho_from``: ``thickness`` is rho = Rs x t, ``bulk`` is 2 pi s x V/I, and
 * ``none`` is no rho for want of a thickness, ``outside_f84`` for a silicon
 * temperature the standard has no coefficients for. With ``temperature_c``
 * and ``dopant_type`` rho is the value at 23 C; Rs never is.
 */
export interface AppliedCorrection {
  alpha?: number | null;
  dopant_type?: ("n" | "p") | null;
  f84_inputs?: ("size" | "shape" | "temperature")[];
  factor?: number | null;
  k_factor?: number | null;
  method: "legacy" | "f84";
  rho_from: "thickness" | "bulk" | "none" | "outside_f84";
  temperature_c?: number | null;
  thickness_error?: number | null;
  thickness_ratio?: number | null;
  thickness_term?: number | null;
}
/**
 * The lateral outline of a thin sample with insulating edges.
 *
 * ``unbounded`` means a sheet large enough that its edges do not matter,
 * which is what the software assumed before it knew about outlines.
 */
export interface SampleGeometry {
  diameter_mm?: number | null;
  length_mm?: number | null;
  shape?: "unbounded" | "circle" | "rectangle";
  width_mm?: number | null;
}

/**
 * A four-point run request without the run: whose profile, which
 * overrides, and -- optionally -- which spot. ``user`` is accepted for
 * ``username``, the name the map routes use.
 */
export interface SpotPreflightRequest {
  overrides?: {
    [k: string]: unknown | undefined;
  };
  spot?: SpotRequest | null;
  username: string;
}
/**
 * One placement of the probe, as the client describes it.
 *
 * The position is optional -- a spot can be a label and nothing more -- but
 * ``x_mm`` and ``y_mm`` only mean something together. ``angle_deg`` is the
 * direction of the probe array, anticlockwise from +x; absent, the run uses
 * the ``fpp_array_angle_deg`` setting.
 */
export interface SpotRequest {
  angle_deg?: number | null;
  index: number;
  label: string;
  map_id: string;
  x_mm?: number | null;
  y_mm?: number | null;
}
