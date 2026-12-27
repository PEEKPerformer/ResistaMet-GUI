// What agents have changed and nobody has seen yet (lib/agentChanges.ts).

import type { Event } from "../generated/events";
import { changed, readChanges, seen } from "../lib/agentChanges.ts";
import { newKeptStore, useStore } from "./store.ts";

const changes = newKeptStore("resistamet.agentChanges", readChanges);

export const applyProfileChanged = (event: Event<"profile_changed">): void => changes.set(changed(changes.get(), event.payload, event.t));
export const seeChanges = (username: string): void => changes.set(seen(changes.get(), username));
export const useAgentChanges = () => useStore(changes);
