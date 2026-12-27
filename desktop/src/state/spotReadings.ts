// The readings behind each spot's mean, for the histograms. They come from the
// run's file, which does not change once the run is over, so each is asked for
// once however often the map is read again.

import { useEffect, useSyncExternalStore } from "react";

interface ReadingsSource {
  mapReadings(mapId: string, user: string, file: string): Promise<number[]>;
}

/** By file name: the readings, or null for a file that could not be read. */
export type Readings = ReadonlyMap<string, number[] | null>;

let known: Readings = new Map();
const asked = new Set<string>();
const listeners = new Set<() => void>();

function keep(file: string, readings: number[] | null): void {
  known = new Map(known).set(file, readings);
  for (const listener of listeners) listener();
}

/** One after another: a map of thirty spots on a network share must not hold
 *  up the next Start. */
export async function loadReadings(api: ReadingsSource, mapId: string, user: string, files: readonly string[]): Promise<void> {
  for (const file of files) {
    if (asked.has(file)) continue;
    asked.add(file);
    try {
      keep(file, await api.mapReadings(mapId, user, file));
    } catch {
      // Without its histogram; asked again when the map is next read.
      asked.delete(file);
      keep(file, null);
    }
  }
}

export function getReadings(): Readings {
  return known;
}

export function useSpotReadings(api: ReadingsSource, mapId: string | null, user: string | null, files: readonly string[]): Readings {
  const wanted = files.join("\n");
  useEffect(() => {
    if (mapId !== null && user !== null && wanted !== "") void loadReadings(api, mapId, user, wanted.split("\n"));
  }, [api, mapId, user, wanted]);
  return useSyncExternalStore((listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, getReadings);
}
