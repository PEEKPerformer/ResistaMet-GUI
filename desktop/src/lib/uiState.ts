// What the window remembers of itself, and for how long.
//
// The lab PC is shared. A launch asks who is measuring and offers whoever was
// last; it does not assume it, because every file is filed under that name.
// The sample name starts empty for the same reason. A reload of the page is
// not a launch: it comes back as it was, in the middle of a run if need be.

import type { Mode } from "../generated/settings";

/** A named test's screen, by the test's id. Marked as one, because a lab may
 *  well call a test of its own "Resistance". */
type TestView = `test:${string}`;
export type View = Mode | TestView | "tests" | "results" | "settings";

export interface UiState {
  view: View;
  /** Who is measuring; null until this launch has been told. */
  username: string | null;
  lastUsername: string | null;
  sampleName: string;
  /** The screen whose Start took this name, for as long as nobody has typed. */
  startedOn: View | null;
  /** The name has counted up `on` one screen only. `other` is what stands in
   *  the field on the far side: elsewhere from there, there from elsewhere. */
  counted: { on: View; other: string } | null;
  logOpen: boolean;
  theme: "dark" | "light" | "system";
}

const FIRST: UiState = { view: "resistance", username: null, lastUsername: null, sampleName: "", startedOn: null, counted: null, logOpen: false, theme: "system" };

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
  const { username: was = null, sampleName: _, logOpen: __, ...kept } = parse(lasting);
  const { username = null, sampleName = "", counted = null, logOpen = false } = parse(launch);
  // Settings are gone to for a reason, which a launch does not have.
  if (kept.view === "settings") kept.view = FIRST.view;
  return { ...FIRST, ...kept, lastUsername: kept.lastUsername ?? was, username, sampleName, counted, logOpen };
}

export function asStored(state: UiState): { lasting: string; launch: string } {
  const { username, sampleName, startedOn: _, counted, logOpen, ...lasting } = state;
  return { lasting: JSON.stringify(lasting), launch: JSON.stringify({ username, sampleName, counted, logOpen }) };
}

export function withOperator(state: UiState, username: string): UiState {
  if (username === state.username) return state;
  return { ...withSample(state, ""), username, lastUsername: username };
}

/** Typed: it is the name on every screen, and nothing changes it. */
export const withSample = (state: UiState, sampleName: string): UiState => ({ ...state, sampleName, startedOn: null, counted: null });

/** A run of this sample has started on a screen. Another name was typed while
 *  it was on its way: that one stays. */
export const withStart = (state: UiState, startedOn: View, sample: string): UiState => (state.sampleName === sample ? { ...withSample(state, sample), startedOn } : state);

/** The run started here has its result: on to the sample after it, on this
 *  screen. On the others the same sample may be measured next. */
export function withNextSample(state: UiState, next: string): UiState {
  if (state.startedOn !== state.view) return state;
  return { ...state, sampleName: next, startedOn: null, counted: { on: state.view, other: state.sampleName } };
}

export function withView(state: UiState, view: View): UiState {
  const { counted, sampleName } = state;
  const across = counted !== null && (state.view === counted.on) !== (view === counted.on);
  return { ...state, view, ...(across && { sampleName: counted.other, counted: { ...counted, other: sampleName } }) };
}
