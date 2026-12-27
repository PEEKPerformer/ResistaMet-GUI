/* eslint-disable */
// GENERATED from contracts/*.schema.json by desktop/scripts/generate-types.mjs.
// Do not edit. Regenerate with `npm run gen:types`.

/**
 * The ``fields`` of an answer to ``safety_voltage_ack``.
 *
 * ``silence_for_profile`` silences the warning on the run's profile for
 * good; ``silence_for_days`` for that many days from the answer. Either
 * is saved only with ``acknowledge``: a person who cancelled has not
 * agreed to stop being asked. One or the other, not both. Unknown keys
 * are refused, so a misspelt one is an error rather than a silence that
 * quietly never happened.
 *
 * The silence applies to the runs a person starts; a run an agent
 * started asks regardless (``docs/design/mcp_layer.md`` M5).
 */
export interface SafetyAckFields {
  silence_for_days?: number | null;
  silence_for_profile?: boolean;
}

/**
 * One session: its state and the run it is on, or was last on.
 */
export interface SessionStatus {
  instrument: InstrumentInfo | null;
  instrument_state: InstrumentStatePayload | null;
  last_seq: number;
  mode: ("resistance" | "source_v" | "source_i" | "four_point" | "sweep" | "vdp") | null;
  path: string | null;
  pending_prompt: PendingPrompt | null;
  run_id: string | null;
  started_by: string | null;
  state: "idle" | "identifying" | "running" | "paused" | "awaiting_prompt" | "stopping";
}
/**
 * The SourceMeter as last seen: what ``identify`` returns, and the data
 * of a run's ``instrument_connected`` event. ``model`` is None when the
 * *IDN? reply names a model the limits table does not know.
 */
export interface InstrumentInfo {
  address: string;
  idn: string;
  max_power_w: number | null;
  max_source_i: number | null;
  max_source_v: number | null;
  model: string | null;
}
/**
 * What the instrument reports it is doing, beside what the run asked for.
 *
 * Sent at the run's first reading and whenever ``reported`` changes, not per
 * sample. ``reported`` is read from the status word that came with a
 * reading; nothing else is evidence of 4-wire sense. It is null when the
 * word could not be read, or when its layout is not confirmed for the model
 * (``unverified_because``). A disagreement that ends the run is an
 * ``error`` with code ``state_mismatch``, after this event or, where the
 * run goes on in spite of it, after the last reading.
 */
export interface InstrumentStatePayload {
  asked: AskedState;
  reported?: ReportedState | null;
  status_word?: number | null;
  unverified_because?: ("model" | "unreadable") | null;
}
/**
 * What a run asks of the instrument, in the terms of the status word.
 *
 * ``None`` where the run does not ask: auto-ohms and offset compensation
 * outside the ohms function. The terminals are not here: a run does not ask
 * for them, its *RST selects the front ones.
 */
export interface AskedState {
  auto_ohms?: boolean | null;
  filter?: boolean;
  measure: "voltage" | "current" | "resistance";
  offset_compensation?: boolean | null;
  sense: "2-wire" | "4-wire";
  source: "voltage" | "current";
}
/**
 * What the instrument said it was doing, from one status word.
 *
 * ``measure`` lists every function that was on. ``auto_ohms`` and
 * ``offset_compensation`` are ``None`` unless resistance was measured:
 * their bits are set or clear in the other functions too, and mean nothing
 * there.
 */
export interface ReportedState {
  auto_ohms?: boolean | null;
  filter: boolean;
  measure: ("voltage" | "current" | "resistance")[];
  offset_compensation?: boolean | null;
  sense: "2-wire" | "4-wire";
  source: "voltage" | "current";
  terminals: "front" | "rear";
}
/**
 * The question a run is parked on. Same fields as the ``prompt`` event.
 */
export interface PendingPrompt {
  detail: {
    [k: string]: unknown | undefined;
  };
  kind: "vdp_geometry" | "safety_voltage_ack" | "cable_null_shorted" | "fpp_current_decision";
  options: string[];
  prompt_id: string;
  requires_human: boolean;
}
