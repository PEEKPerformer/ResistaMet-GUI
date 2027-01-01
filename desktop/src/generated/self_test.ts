/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * What is known of the health of the instrument that was last seen.
 */
export interface InstrumentRecord {
  last_calibrated: string | null;
  last_self_test: Check | null;
  lines: Check[];
  model: string;
  next_resistor: NextResistor | null;
  remind: boolean;
  reminders_off: boolean;
  resistors: KnownResistor[];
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
 * One more resistor, and the ranges that only it would add.
 */
export interface NextResistor {
  ohms: number;
  ranges: RangeResult[];
  watts: number;
}
/**
 * One range in the verdict. ``plus`` and ``minus`` are the directions, and
 * ``zero`` is the reading at nothing; None is not tested.
 */
export interface RangeResult {
  full_scale: number;
  minus?: ("pass" | "fail") | null;
  notices: number | null;
  plus?: ("pass" | "fail") | null;
  quantity: "A" | "V";
  said?: string;
  tested: boolean;
  tried_to: number | null;
  zero?: ("pass" | "fail") | null;
}
/**
 * One with a name, as it was last entered.
 */
export interface KnownResistor {
  date: string;
  four_leads: boolean;
  name: string;
  ohms: number;
  watts: number;
}

/**
 * Which ranges a resistor would test, before anything is measured.
 */
export interface SelfTestPlan {
  model: string;
  ranges: RangeResult[];
  seconds: number;
  takes_watts: number;
}
/**
 * What a person enters. ``resistor`` is a label: with the same one as last
 * time, the change since then is worth saying.
 */
export interface SelfTestRequest {
  four_leads?: boolean;
  ohms: number;
  resistor?: string;
  username: string;
  watts: number;
}

/**
 * Where the self-test is, or how the last one of this program went.
 */
export interface SelfTestState {
  done: number;
  of: number;
  problem: ConnectionDiagnosis | null;
  result: SelfTestResult | null;
  running: boolean;
}
/**
 * What is wrong, what to check next, and what was found on the way.
 */
export interface ConnectionDiagnosis {
  address?: string;
  code:
    | "no_visa_library"
    | "no_adapter"
    | "adapter_without_driver"
    | "adapter_fault"
    | "no_answer"
    | "unsupported_model"
    | "wrong_command_set"
    | "busy_resistamet"
    | "busy_other_program"
    | "permission_denied"
    | "timeout"
    | "link_lost"
    | "bad_address"
    | "not_shorted"
    | "other_resistor"
    | "output_runs_away"
    | "unknown";
  detail?: string;
  identity?: string | null;
  next_step: string;
  on_bus?: string[] | null;
  title: string;
}
export interface SelfTestResult {
  compare: Compared | null;
  date: string;
  file: string;
  functions: FunctionResult[];
  headline: string;
  instrument: string;
  last_calibrated: string | null;
  not_kept: string | null;
  ohms: number | null;
  ohms_entered: number;
  ohms_within: number | null;
  ranges: RangeResult[];
  resistor: string;
  since_last: SinceLast | null;
  terminals: "front" | "rear";
  user: string;
  verdict: "pass" | "fail";
  watts: number;
}
/**
 * What the next self-test with the same resistor is compared with: by four leads
 * where they were on, for what two add is another thing every time.
 */
export interface Compared {
  four_leads: boolean;
  ohms: number;
  within: number;
}
/**
 * Something the instrument does that is no range: whether a limit holds the
 * source, whether four leads read as two.
 */
export interface FunctionResult {
  minus?: ("pass" | "fail") | null;
  name: "current limit" | "voltage limit" | "four leads";
  plus?: ("pass" | "fail") | null;
  said?: string;
  tried_at?: number | null;
}
/**
 * The same resistor in the self-test before this one.
 */
export interface SinceLast {
  calibrated_since: boolean;
  change: number;
  date: string;
  notable: boolean;
  other: Other | null;
  within: number;
}
/**
 * What another resistor says of a change: it has changed ``as_much``, or ``not`` at all.
 */
export interface Other {
  changed: "as_much" | "not";
  name: string;
}
