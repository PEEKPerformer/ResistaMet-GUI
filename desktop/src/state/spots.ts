// Four-point spots and the map they belong to.
//
// A spot is a run: the backend records it in the run's file, works out its
// statistics, and assembles the map from the files (GET /maps/{id}). This
// store holds what the UI adds to that -- which map the next run joins, what
// the next spot is called and where it is -- and caches what the backend
// says: the map, the last spot's statistics, the last geometry warning.
// No arithmetic on measured values happens here.
//
// Which map (lib/map/mapId.ts): a map is the runs of one operator on one
// sample name. A new one starts when the application starts, when the operator
// or the sample name changes, and on "New map". The id is minted when a run needs it, not while a name is typed.
// A reload of the page is not an application start: the current map is kept
// in localStorage, and sessionStorage -- which a reload keeps and a restart
// does not -- tells the two apart.

import type { Event, GeometryWarningPayload, SpotCompletePayload } from "../generated/events";
import type { SpotMap } from "../generated/maps";
import type { SpotRequest } from "../generated/settings";
import { newMapId, nextFreeIndex, randomToken, sameOwner, spotLabel, type MapOwner } from "../lib/map/mapId.ts";
import { keepStored, newStore, stored, useStore } from "./store.ts";

/** Open question 3 of the spots design. false: a map outlives the
 *  application, and coming back to a sample continues its map. */
const NEW_MAP_ON_APP_START = true;

const CURRENT_KEY = "resistamet.map.current";
const SESSION_KEY = "resistamet.map.session";

interface CurrentMap extends MapOwner {
  mapId: string;
}

export interface SpotsState {
  /** The map the next run joins, if it is for the same operator and sample. */
  current: CurrentMap | null;
  /** GET /maps/{current.mapId}, or null before the map's first run. */
  map: SpotMap | null;
  mapError: string | null;
  /** The spot of the four-point run in progress, as run_started reported it. */
  running: SpotRequest | null;
  /** The backend's statistics for the last four-point run. */
  lastSpot: SpotCompletePayload | null;
  /** What the backend said about the position of the run in progress, or of
   *  the last one. */
  warning: GeometryWarningPayload | null;
  /** Bumped by every spot_complete: the map has changed on disk. */
  completions: number;
  /** The name of a spot that is measured again. Empty: the automatic name. */
  label: string;
  /** The next run measures this spot again instead of a new one. */
  redo: { index: number; label: string } | null;
  /** Where the operator put the next spot, mm from the sample's centre, y up.
   *  Null: where the pattern has it, or nowhere. */
  pending: { x_mm: number; y_mm: number } | null;
}

function loadCurrent(): CurrentMap | null {
  const freshStart = stored(SESSION_KEY, "session") === null;
  keepStored(SESSION_KEY, "1", "session");
  if (freshStart && NEW_MAP_ON_APP_START) keepStored(CURRENT_KEY, null);
  try {
    const { mapId, user, sample } = JSON.parse(stored(CURRENT_KEY) ?? "{}") as Partial<CurrentMap>;
    return typeof mapId === "string" && typeof user === "string" && typeof sample === "string" ? { mapId, user, sample } : null;
  } catch {
    return null;
  }
}

const saveCurrent = (current: CurrentMap | null): void => keepStored(CURRENT_KEY, current && JSON.stringify(current));

const spots = newStore<SpotsState>({
  current: loadCurrent(),
  map: null,
  mapError: null,
  running: null,
  lastSpot: null,
  warning: null,
  completions: 0,
  label: "",
  redo: null,
  pending: null,
});
export const getSpots = spots.get;
export const useSpots = () => useStore(spots);
const change = (part: Partial<SpotsState>): void => spots.set({ ...spots.get(), ...part });

/** The current map's id, if it belongs to this operator and sample. */
export function activeMapId(s: SpotsState, owner: MapOwner | null): string | null {
  return owner !== null && s.current !== null && sameOwner(s.current, owner) ? s.current.mapId : null;
}

/** The map as last fetched, if it is the active one. */
export function activeMap(s: SpotsState, owner: MapOwner | null): SpotMap | null {
  const id = activeMapId(s, owner);
  return id !== null && s.map !== null && s.map.map_id === id ? s.map : null;
}

/** The map the next run by `owner` joins, minted now if there is none. */
function ensureMapId(owner: MapOwner): string {
  const existing = activeMapId(getSpots(), owner);
  if (existing !== null) return existing;
  const current = { user: owner.user, sample: owner.sample.trim(), mapId: newMapId(owner.sample, new Date(), randomToken()) };
  saveCurrent(current);
  change({ current, map: null, mapError: null, redo: null });
  return current.mapId;
}

/** The index the next run carries: the spot being redone, or a new one. */
export function nextIndex(s: SpotsState, map: SpotMap | null): number {
  return s.redo?.index ?? nextFreeIndex((map?.spots ?? []).map((spot) => spot.index));
}

/** The spot block of a four-point run that starts at `at`, as things were when
 *  it was `asked` for. `map` is the map as just fetched, so the index is free
 *  even if a run ended a moment ago. */
export function spotForRun(owner: MapOwner, map: SpotMap | null, at: SpotsState["pending"], asked = getSpots()): SpotRequest {
  const mapId = activeMapId(asked, owner) ?? ensureMapId(owner);
  const index = nextIndex(asked, map !== null && map.map_id === mapId ? map : null);
  const spot: SpotRequest = { map_id: mapId, index, label: spotLabel(asked.label, index) };
  if (at) {
    spot.x_mm = at.x_mm;
    spot.y_mm = at.y_mm;
  }
  return spot;
}

/** Go on with an earlier map: the next run is its next spot. */
export function openMap(current: CurrentMap): void {
  saveCurrent(current);
  change({ current, map: null, mapError: null, lastSpot: null, warning: null, label: "", redo: null, pending: null });
}

/** Forget the map: the next run starts a new one. */
export function startNewMap(): void {
  saveCurrent(null);
  change({ current: null, map: null, mapError: null, lastSpot: null, warning: null, label: "", redo: null, pending: null });
}

export function setMap(map: SpotMap | null): void {
  change({ map, mapError: null });
}

/** The map could not be read. What was last read of it stays. */
export function setMapError(reason: string): void {
  change({ mapError: reason });
}

/** Redo takes the spot's name and, when it had one, its position: the same
 *  spot is the same place unless the operator moves it. Cancelling gives
 *  both back. */
export function setRedo(redo: SpotsState["redo"], position: SpotsState["pending"] = null): void {
  change({ redo, label: redo ? redo.label : "", pending: redo ? (position ?? getSpots().pending) : null });
}

/** Moving the spot answers a refusal: what the backend said about the old
 *  position is not about the new one. */
export function setPending(pending: SpotsState["pending"]): void {
  change({ pending, warning: getSpots().warning?.refused ? null : getSpots().warning });
}

// --- events ---------------------------------------------------------------

export function applySpotRunStarted(event: Event<"run_started">): void {
  if (event.payload.mode !== "four_point") return;
  change({ running: spotOf(event.payload.settings?.spot), lastSpot: null, warning: null });
}

export function applySpotRunEnded(): void {
  if (getSpots().running !== null) change({ running: null });
}

function spotOf(raw: unknown): SpotRequest | null {
  if (typeof raw !== "object" || raw === null) return null;
  const spot = raw as Partial<SpotRequest>;
  if (typeof spot.map_id !== "string" || typeof spot.index !== "number" || typeof spot.label !== "string") return null;
  return spot as SpotRequest;
}

export function applyGeometryWarning(event: Event<"geometry_warning">): void {
  change({ warning: event.payload });
}

/** The run's file is closed and its spot is in the map: the name, the redo
 *  and the position have been used. A refused spot keeps them, so the
 *  operator can move it and try again. */
export function applySpotComplete(event: Event<"spot_complete">): void {
  change({ lastSpot: event.payload, completions: getSpots().completions + 1, label: "", redo: null, pending: null });
}
