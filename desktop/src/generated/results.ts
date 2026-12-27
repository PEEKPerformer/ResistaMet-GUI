/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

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
 * accuracy, the scatter about a line, both. ``sd`` is the spread of the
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
