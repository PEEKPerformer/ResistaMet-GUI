/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * Runs of one kind side by side. ``mean`` and ``sd`` are between samples,
 * each counting once; ``sd`` is null for fewer than two.
 */
export interface Comparison {
  left_out: LeftOut[];
  mean: number | null;
  n: number;
  name: string;
  quantity: ("r" | "v" | "i") | null;
  rsd_pct: number | null;
  runs: RunEntry[];
  samples: SampleValue[];
  sd: number | null;
  unit: string;
}
export interface LeftOut {
  id: string;
  reason: string;
  sample: string;
}
/**
 * A run, or the four-point runs of one film (``spots``).
 *
 * ``id`` names it to every ``/results`` route: a run's is the full path of
 * its file. ``state``: ``finished`` runs closed their file, ``going`` is the
 * run this backend is on, ``cut_off`` has no end block, and ``unreadable``
 * says why in ``error``.
 */
export interface RunEntry {
  doubts: string[];
  duration_s: number | null;
  end_reason: string | null;
  error: string | null;
  figure: RunFigure | null;
  folder: string;
  id: string;
  mode: string | null;
  modified: number;
  name: string;
  operator: string | null;
  sample: string;
  settings: RunSetting[];
  size: number;
  spot: RunSpot | null;
  spots: RunEntry[];
  started_at: number;
  state: "finished" | "going" | "cut_off" | "unreadable";
  test: RunTestName | null;
}
/**
 * The one number a run is listed by.
 *
 * ``u`` is one standard uncertainty and ``u_is`` what of: the instrument's
 * accuracy, the scatter about a line, both. Where ``u_is`` names a ``k``,
 * ``u`` is that many of them: a test's result has the test's own. ``sd`` is the spread of the
 * ``n`` readings, or of a film's spots. ``worked_out``: the file records no
 * result, and this one is from its rows.
 */
export interface RunFigure {
  n: number | null;
  name: string;
  quantity: ("r" | "v" | "i") | null;
  sd: number | null;
  u: number | null;
  u_is: string;
  unit: string;
  value: number | null;
  worked_out: boolean;
}
/**
 * One of the settings that say how a number was got. ``value`` is in
 * base units, or a word.
 */
export interface RunSetting {
  name: string;
  unit: string;
  value: number | string;
}
/**
 * Which placement of a film a four-point run was. ``counted``: it is one
 * of those the film's figure is made of.
 */
export interface RunSpot {
  counted: boolean;
  index: number;
  label: string;
  map_id: string;
}
/**
 * The named test a run carried out.
 */
export interface RunTestName {
  id: string;
  name: string;
  version: number | null;
}
/**
 * What one sample came out at: the mean of its runs, when there are more.
 */
export interface SampleValue {
  runs: string[];
  sample: string;
  value: number;
}

/**
 * One run opened: ``GET /results/run``.
 *
 * ``summary`` is what ``GET /results/summary`` gives for its file; a film
 * has none of its own. ``text`` is there for a file the person handed over
 * (``POST /results/given``), which no other route can read again.
 */
export interface RunDetail {
  run: RunEntry;
  summary: {
    [k: string]: unknown | undefined;
  } | null;
  text: string | null;
}
/**
 * One page of the record. ``total`` counts what matches in the files read
 * so far, and ``unread`` the files that have not been read yet: ask again
 * until it is 0. ``missing`` names data folders that are not there.
 */
export interface RunList {
  files: number;
  missing: string[];
  runs: RunEntry[];
  total: number;
  unread: number;
}