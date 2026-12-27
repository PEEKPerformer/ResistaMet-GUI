// The mark just made, waiting for a label that may never come.

import { useSyncExternalStore } from "react";
import type { Event } from "../generated/events";

export interface MarkOffer {
  /** Elapsed time of the row that carries the mark; null until it is written. */
  rowS: number | null;
}

let offer: MarkOffer | null = null;
const listeners = new Set<() => void>();

function publish(next: MarkOffer | null): void {
  if (next === offer) return;
  offer = next;
  for (const listener of listeners) listener();
}

/** A mark has been sent. It replaces an offer nobody took up. */
export function offerLabel(): void {
  publish({ rowS: null });
}

export function withdrawOffer(): void {
  publish(null);
}

export function applyMarkedRow(event: Event<"sample">): void {
  if (offer !== null && offer.rowS === null && event.payload.event_marker) publish({ rowS: event.payload.elapsed_s });
}

export function getMarkOffer(): MarkOffer | null {
  return offer;
}

export function useMarkOffer(): MarkOffer | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getMarkOffer,
  );
}
