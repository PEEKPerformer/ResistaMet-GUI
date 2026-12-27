/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * ``GET /tests/checks``: every instrument with a log in the data directory.
 */
export interface InstrumentChecks {
  instruments: InstrumentLog[];
}
/**
 * The newest checks of one instrument, oldest first.
 */
export interface InstrumentLog {
  checks: Check[];
  model: string;
  serial: string;
}
/**
 * One line of a log. ``date`` is ISO 8601 with its offset; ``value`` and
 * ``uncertainty`` are in ``unit`` and null when the check gave no result.
 */
export interface Check {
  date: string;
  departures: string;
  file: string;
  headline: string;
  inputs: string;
  reason: string;
  sample: string;
  test: string;
  uncertainty: number | null;
  unit: string;
  user: string;
  valid: boolean;
  value: number | null;
  verdict: string | null;
}

/**
 * A request to keep a test: a copy of ``based_on`` with ``settings`` and
 * ``inputs`` changed or, without one, a plain ``mode``'s settings.
 *
 * Saving under a title that is already there adds a version to that test.
 * ``why`` is written beside every fixed setting that changes.
 */
export interface SaveTest {
  based_on?: TestRequest | null;
  inputs?: {
    [k: string]: unknown | undefined;
  };
  mode?: string | null;
  settings?: {
    [k: string]: boolean | number | string | undefined;
  };
  shared?: boolean;
  title: string;
  username: string;
  why?: string;
}
/**
 * The test a run is asked to carry out (``testdefs``), and what was
 * entered for it. ``version`` left out is the newest; one that is given and
 * is no longer there is refused rather than replaced.
 */
export interface TestRequest {
  id: string;
  inputs?: {
    [k: string]: unknown | undefined;
  };
  version?: number | null;
}

/**
 * ``never_held``: settings a run can be given and a test may not hold,
 * with the reason, so that a client leaves them out of what it saves.
 */
export interface TestList {
  never_held: {
    [k: string]: string | undefined;
  };
  tests: Listed[];
  unreadable: Unreadable[];
}
/**
 * A test as a client lists it: the definition whole, its hash, whose it
 * is, who saved this version and when (ISO 8601; null for a shipped one),
 * and the same definition as a page of Markdown.
 */
export interface Listed {
  definition: Definition;
  hash: string;
  page: string;
  saved_at?: string | null;
  saved_by?: string | null;
  scope: "built-in" | "shared" | "personal";
}
/**
 * One test, whole. See the module's docstring and ``docs/tests.md``.
 */
export interface Definition {
  asks?: string | null;
  based_on?: string | null;
  calculator?: string | null;
  confirms?: string[];
  does_not?: string[];
  ends_after?: string | null;
  fixed?: {
    [k: string]: Fixed | undefined;
  };
  further_reading?: string[];
  headline?: string | null;
  id: string;
  inputs?: {
    [k: string]: Input | undefined;
  };
  instrument_log?: boolean;
  mode: "resistance" | "source_v" | "source_i" | "four_point" | "sweep" | "vdp";
  open?: {
    [k: string]: Open | undefined;
  };
  plot?: Plot | null;
  prechecks?: string[];
  procedure?: string[];
  purpose: string;
  records?: {
    [k: string]: string | undefined;
  };
  step?: HandStep | null;
  title: string;
  version: number;
}
/**
 * A setting the test holds, and why. A person may still change it.
 */
export interface Fixed {
  reason: string;
  value: boolean | number | string;
}
/**
 * Something the test has to be told that is not an instrument setting.
 *
 * Without a default it must be entered, unless it is optional.
 */
export interface Input {
  above?: number | null;
  at_least?: number | null;
  default?: number | string | null;
  kind?: "number" | "whole number" | "text";
  label: string;
  note?: string;
  optional?: boolean;
  unit?: string;
}
/**
 * A setting left to the person. No suggestion: the profile's value.
 */
export interface Open {
  note?: string;
  suggested?: boolean | number | string | null;
}
/**
 * What the test's plot shows: columns of the file, or of the result.
 */
export interface Plot {
  x: string;
  y: string;
}
/**
 * A quantity set by hand during the run; its value is typed at each step.
 */
export interface HandStep {
  quantity: string;
  unit?: string;
}
/**
 * A saved test this version of the program cannot use, and why.
 */
export interface Unreadable {
  id: string;
  reason: string;
}

/**
 * What a run's file says about its test, before the first reading.
 *
 * ``definition`` is the hash of the definition used. ``inputs`` has every
 * input, null where an optional one was left empty.
 */
export interface TestRecord {
  based_on?: string | null;
  definition: string;
  departures: {
    [k: string]: Departure | undefined;
  };
  id: string;
  inputs: {
    [k: string]: unknown | undefined;
  };
  prechecks: {
    [k: string]: CheckFound | undefined;
  };
  title: string;
  version: number;
}
/**
 * A setting the test fixes and this run does not keep.
 */
export interface Departure {
  test: boolean | number | string;
  used: unknown;
}
export interface CheckFound {
  message: string;
  status: "ok" | "warning" | "skipped" | "refused";
}
