// What the window remembers of itself, and for how long.
//
// The lab PC is shared. A launch asks who is measuring and offers whoever was
// last; it does not assume it, because every file is filed under that name.
// The sample name starts empty for the same reason. A reload of the page is
// not a launch: it comes back as it was, in the middle of a run if need be.

import type { Mode } from "../generated/settings";
import { nextSample } from "./nextSample.ts";

/** A named test's screen, by the test's id. Marked as one, because a lab may
 *  well call a test of its own "Resistance". */
type TestView = `test:${string}`;
export type View = Mode | TestView | "tests" | "results" | "settings";

export interface UiState {
  view: View;
  /** Who is measuring; null until this launch has been told. */
  username: string | null;
  lastUsername: string | null;
  /** The sample in hand: the name last typed, or last started with. */
  sample: string;
  /** The names that have a result, by the screen that gave it. */
  measured: Partial<Record<View, readonly string[]>>;
  /** The run this window started last, and where; null once a name is typed. */
  started: { runId: string; on: View } | null;
  logOpen: boolean;
  theme: "dark" | "light" | "system";
}

const FIRST: UiState = { view: "resistance", username: null, lastUsername: null, sample: "", measured: {}, started: null, logOpen: false, theme: "system" };

function parse(text: string | null): Partial<UiState> {
  try {
    const value: unknown = text ? JSON.parse(text) : null;
    return typeof value === "object" && value !== null ? value : {};
  } catch {
    return {};
  }
}

/** `lasting` outlives the app, `launch` only a reload. */
export function restoreUi(lasting: string | null, launch: string | null): UiState {
  // An earlier version kept these three in `lasting`.
  const { username: was = null, sampleName: _, logOpen: __, ...kept } = parse(lasting) as Partial<UiState> & { sampleName?: string };
  const { username = null, sample = "", measured = {}, started = null, logOpen = false } = parse(launch);
  // Settings are gone to for a reason, which a launch does not have.
  if (kept.view === "settings") kept.view = FIRST.view;
  return { ...FIRST, ...kept, lastUsername: kept.lastUsername ?? was, username, sample, measured, started, logOpen };
}

export function asStored(state: UiState): { lasting: string; launch: string } {
  const { username, sample, measured, started, logOpen, ...lasting } = state;
  return { lasting: JSON.stringify(lasting), launch: JSON.stringify({ username, sample, measured, started, logOpen }) };
}

export function withOperator(state: UiState, username: string): UiState {
  if (username === state.username) return state;
  return { ...state, username, lastUsername: username, sample: "", measured: {}, started: null };
}

/** What a screen offers: the sample in hand until it has a result there, then
 *  the next name that has none. */
export function nameOn({ sample, measured }: UiState, view: View): string {
  const had = measured[view] ?? [];
  return had.includes(sample.trim()) ? nextSample(sample, had) : sample;
}

/** Typed: it is the name on every screen, also where it has a result already. */
export function withSample(state: UiState, sample: string): UiState {
  const others = Object.entries(state.measured).map(([view, names = []]) => [view, names.filter((name) => name !== sample.trim())]);
  return { ...state, sample, measured: Object.fromEntries(others), started: null };
}

/** A run has started. Another name was typed while it was on its way: that one
 *  stays. */
export const withStart = (state: UiState, runId: string, on: View, sample: string): UiState => (nameOn(state, on) === sample ? { ...state, sample, started: { runId, on } } : state);

/** A run has ended with a result. `of` is its sample, null if not known: run
 *  ids start again with the backend. */
export function withResult(state: UiState, runId: string | null, of: string | null): UiState {
  const { started } = state;
  const sample = state.sample.trim();
  return started === null || started.runId !== runId || (of ?? sample) !== sample ? state : withNames(state, started.on, [sample]);
}

/** Names with a result on the open screen from before this launch, or from
 *  another window. They are passed over; a typed one is not. */
export const withListed = (state: UiState, names: readonly string[]): UiState => (nameOn(state, state.view) === state.sample ? state : withNames(state, state.view, names));

function withNames(state: UiState, view: View, names: readonly string[]): UiState {
  const had = state.measured[view] ?? [];
  const more = names.filter((name) => !had.includes(name));
  return more.length === 0 ? state : { ...state, measured: { ...state.measured, [view]: [...had, ...more] } };
}
