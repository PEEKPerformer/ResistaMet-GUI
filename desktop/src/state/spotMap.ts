// The backend's map of the current sample: fetched into state/spots.ts, and
// asked once more when a run starts, because the next spot's number comes
// from it.

import { ApiError, reasonText } from "../lib/apiError.ts";
import type { MapOwner } from "../lib/map/mapId";
import { ReplyOrder } from "../lib/replyOrder.ts";
import type { MapEditRequest, SpotMap } from "../generated/maps";
import type { SpotRequest } from "../generated/settings";
import { activeMapId, getSpots, setMap, setMapError, spotForRun, type SpotsState } from "./spots.ts";

interface MapSource {
  map(mapId: string, user: string): Promise<SpotMap>;
}

/** Of the map read and the map changed. */
const order = new ReplyOrder();

/** GET the map into the store. Null for a 404: a map whose first run has not
 *  finished (or was refused) has no spots yet. Anything else that goes wrong
 *  is thrown, with the reason left in the store: the map may well have spots,
 *  and nobody here knows which. */
export async function fetchMap(api: MapSource, user: string, mapId: string): Promise<SpotMap | null> {
  const ticket = order.sent();
  const isCurrent = () => order.accepts(ticket) && getSpots().current?.mapId === mapId;
  try {
    const map = await api.map(mapId, user);
    if (isCurrent()) setMap(map);
    return map;
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      if (isCurrent()) setMap(null);
      return null;
    }
    if (isCurrent()) setMapError(reasonText(e));
    throw e;
  }
}

interface MapEditor {
  editMap(mapId: string, user: string, edit: MapEditRequest): Promise<SpotMap>;
}

/** Record a decision about a spot, and show the map as it is with it. */
export async function editSpot(api: MapEditor & MapSource, user: string, mapId: string, edit: MapEditRequest): Promise<void> {
  const ticket = order.sent();
  const map = await api.editMap(mapId, user, edit);
  if (!order.isLast(ticket)) {
    // Another decision, or the end of a run, may be in only one of the replies.
    await fetchMap(api, user, mapId).catch(() => undefined);
  } else if (order.accepts(ticket) && getSpots().current?.mapId === mapId) {
    setMap(map);
  }
}

/** Why a spot cannot be numbered. */
export function mapUnread(reason: string): string {
  return `The map could not be read, so the next spot's number is not known. ${reason}`;
}

/** The spot of a run that starts now. The map is fetched first, so the index
 *  is free even when the previous run ended a moment ago. Without it there is
 *  no run: a guessed index 1 would stand for the real spot 1 in the map. What
 *  is picked while it is fetched, another map or a spot to redo, is not for
 *  this run. */
export async function prepareSpot(api: MapSource, owner: MapOwner, at: SpotsState["pending"] = null): Promise<SpotRequest> {
  const asked = getSpots();
  const mapId = activeMapId(asked, owner);
  if (mapId === null) return spotForRun(owner, null, at);
  try {
    return spotForRun(owner, await fetchMap(api, owner.user, mapId), at, asked);
  } catch (e) {
    throw new Error(mapUnread(reasonText(e)));
  }
}
