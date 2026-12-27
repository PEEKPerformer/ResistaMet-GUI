// Which part of Settings is showing. It is the same part after a look at a
// measurement.

import type { Mode } from "../generated/settings";
import type { Section } from "../lib/profileFields";
import { newStore, useStore } from "./store.ts";

/** A section; of the defaults, those of one mode. */
export type Place = Exclude<Section, "defaults"> | `defaults:${Mode}`;

const place = newStore<Place>("instrument");
export const showPlace = place.set;
export const usePlace = () => useStore(place);
