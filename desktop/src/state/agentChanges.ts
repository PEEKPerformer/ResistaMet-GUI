// What agents have changed and nobody has seen yet (lib/agentChanges.ts).

import { useSyncExternalStore } from "react";
import type { Event } from "../generated/events";
import { changed, readChanges, seen, type AgentChanges } from "../lib/agentChanges.ts";

const KEY = "resistamet.agentChanges";

function load(): AgentChanges {
  try {
    return readChanges(localStorage.getItem(KEY));
  } catch {
    return readChanges(null);
  }
}

let state = load();
const listeners = new Set<() => void>();

function publish(next: AgentChanges): void {
  if (next === state) return;
  state = next;
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // storage unavailable: they are announced again after a reload
  }
  for (const listener of listeners) listener();
}

export const applyProfileChanged = (event: Event<"profile_changed">): void => publish(changed(state, event.payload, event.t));
export const seeChanges = (username: string): void => publish(seen(state, username));

export function useAgentChanges(): AgentChanges {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );
}
