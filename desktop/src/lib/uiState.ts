// What the window remembers of itself, and for how long.
//
// The lab PC is shared. A launch asks who is measuring and offers whoever was
// last; it does not assume it, because every file is filed under that name.
// The sample name starts empty for the same reason. A reload of the page is
// not a launch: it comes back as it was, in the middle of a run if need be.

import type { Mode } from "../generated/settings";

/** A named test's screen, by the test's id. Marked as one, because a lab may
 *  well call a test of its own "Resistance". */
export type TestView = `test:${string}`;
export type View = Mode | TestView | "tests" | "results" | "settings";

export interface UiState {
  view: View;
  /** Who is measuring; null until this launch has been told. */
  username: string | null;
  lastUsername: string | null;
  sampleName: string;
  logOpen: boolean;
  theme: "dark" | "light" | "system";
}

const FIRST: UiState = { view: "resistance", username: null, lastUsername: null, sampleName: "", logOpen: false, theme: "system" };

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
  const { username = null, sampleName = "", logOpen = false } = parse(launch);
  // Settings are gone to for a reason, which a launch does not have.
  if (kept.view === "settings") kept.view = FIRST.view;
  return { ...FIRST, ...kept, lastUsername: kept.lastUsername ?? was, username, sampleName, logOpen };
}

export function asStored(state: UiState): { lasting: string; launch: string } {
  const { username, sampleName, logOpen, ...lasting } = state;
  return { lasting: JSON.stringify(lasting), launch: JSON.stringify({ username, sampleName, logOpen }) };
}

export function withOperator(state: UiState, username: string): UiState {
  if (username === state.username) return state;
  return { ...state, username, lastUsername: username, sampleName: "" };
}
