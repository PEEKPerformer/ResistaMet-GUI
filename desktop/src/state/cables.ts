// Which cable this bench uses for each lead, so that the drawing shows the
// ones in the operator's hand. It belongs to the bench, not to a person or a
// sample: kept on this PC, whoever is measuring.
//
// None is assumed. A colour nobody has set could be the wrong lead's.

import { useSyncExternalStore } from "react";
import type { Cable } from "../instrument/circuit/VdpWiring";
import { LEADS, type Lead } from "../instrument/circuit/vdpMoves.ts";

export type Cables = Partial<Record<Lead, Cable>>;

/** Colours leads are sold in. */
export const CABLE_COLOURS: readonly Cable[] = [
  { name: "red", colour: "#c8202c" },
  { name: "black", colour: "#1b1b1b" },
  { name: "blue", colour: "#2f7fd0" },
  { name: "yellow", colour: "#f2c200" },
  { name: "green", colour: "#2e8b45" },
  { name: "white", colour: "#ffffff" },
  { name: "grey", colour: "#8c9294" },
  { name: "brown", colour: "#7a4a24" },
  { name: "orange", colour: "#ea7a1e" },
  { name: "violet", colour: "#7b4aa6" },
];

const named = (name: unknown): Cable | undefined => CABLE_COLOURS.find((cable) => cable.name === name);

/** The stored names; anything else in there is as good as not set. */
export function readCables(text: string | null): Cables {
  try {
    const stored = JSON.parse(text ?? "{}") as Partial<Record<Lead, unknown>> | null;
    return Object.fromEntries(LEADS.flatMap((lead) => (named(stored?.[lead]) ? [[lead, named(stored?.[lead])]] : [])));
  } catch {
    return {};
  }
}

/** `name` null, or not a colour there is: not set. */
export function withCable(cables: Cables, lead: Lead, name: string | null): Cables {
  const { [lead]: _, ...others } = cables;
  const cable = named(name);
  return cable ? { ...others, [lead]: cable } : others;
}

export const storedCables = (cables: Cables): string => JSON.stringify(Object.fromEntries(LEADS.flatMap((lead) => (cables[lead] ? [[lead, cables[lead].name]] : []))));

const KEY = "resistamet.cables";

function load(): Cables {
  try {
    return readCables(localStorage.getItem(KEY));
  } catch {
    return {};
  }
}

let cables = load();
const listeners = new Set<() => void>();

export function setCable(lead: Lead, name: string | null): void {
  cables = withCable(cables, lead, name);
  try {
    localStorage.setItem(KEY, storedCables(cables));
  } catch {
    // storage full or unavailable; they hold until the window closes
  }
  for (const listener of listeners) listener();
}

export function useCables(): Cables {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => cables,
    () => cables,
  );
}
