// The mark just made, waiting for a label that may never come.

import type { Event } from "../generated/events";
import { newStore, useStore } from "./store.ts";

interface MarkOffer {
  /** Elapsed time of the row that carries the mark; null until it is written. */
  rowS: number | null;
}

const offer = newStore<MarkOffer | null>(null);

/** A mark has been sent. It replaces an offer nobody took up. */
export const offerLabel = (): void => offer.set({ rowS: null });
export const withdrawOffer = (): void => offer.set(null);

export function applyMarkedRow(event: Event<"sample">): void {
  if (offer.get()?.rowS === null && event.payload.event_marker) offer.set({ rowS: event.payload.elapsed_s });
}

export const getMarkOffer = offer.get;
export const useMarkOffer = () => useStore(offer);
