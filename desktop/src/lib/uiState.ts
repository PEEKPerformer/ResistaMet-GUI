// What the window remembers of itself, and for how long.
//
// The lab PC is shared. A launch asks who is measuring and offers whoever was
// last; it does not assume it, because every file is filed under that name.
// The sample name starts empty for the same reason. A reload of the page is
// not a launch: it comes back as it was, in the middle of a run if need be.

import type { Mode } from "../generated/settings";

export type View = Mode | "results";

export interface UiState {
  view: View;
  /** Who is measuring; null until this launch has been told. */
  username: string | null;
  lastUsername: string | null;
  sampleName: string;
  logOpen: boolean;
  theme: "dark" | "light" | "system";
}

const FIRST: UiState = { view: "resistance", username: null, lastUsername: null, sampleName: "", logOpen: true, theme: "dark" };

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
  // An earlier version kept the operator and the sample name in `lasting`.
  const { username: was = null, sampleName: _, ...kept } = parse(lasting);
  const { username = null, sampleName = "" } = parse(launch);
  return { ...FIRST, ...kept, lastUsername: kept.lastUsername ?? was, username, sampleName };
}

export function asStored(state: UiState): { lasting: string; launch: string } {
  const { username, sampleName, ...lasting } = state;
  return { lasting: JSON.stringify(lasting), launch: JSON.stringify({ username, sampleName }) };
}

export function withOperator(state: UiState, username: string): UiState {
  if (username === state.username) return state;
  return { ...state, username, lastUsername: username, sampleName: "" };
}
