import { test } from "node:test";
import assert from "node:assert/strict";
import type { SpotMap } from "../generated/maps.ts";
import { ApiError } from "../lib/apiError.ts";
import { editSpot, fetchMap, prepareSpot } from "./spotMap.ts";
import { getSpots, openMap, setRedo, startNewMap } from "./spots.ts";

const ADA = { user: "ada", sample: "film 3" };
const mapOf = (mapId: string, indices: number[]) => ({ map_id: mapId, spots: indices.map((index) => ({ index })) }) as unknown as SpotMap;
const withSpots = (indices: number[]) => ({ map: (id: string) => Promise.resolve(mapOf(id, indices)) });
const failing = (status: number, detail: string) => ({ map: () => Promise.reject(new ApiError(status, detail)) });

/** A map that has had its first run started. */
async function begun(): Promise<string> {
  startNewMap();
  return (await prepareSpot(withSpots([]), ADA)).map_id;
}

test("the next spot takes the number after the last one of the map as it is now", async () => {
  const mapId = await begun();
  const spot = await prepareSpot(withSpots([1, 2, 5]), ADA);
  assert.deepEqual([spot.map_id, spot.index], [mapId, 6]);
});

test("a map that cannot be read starts no run: spot 1 may be there already", async () => {
  const mapId = await begun();
  await prepareSpot(withSpots([1, 2, 3]), ADA);
  await assert.rejects(prepareSpot(failing(500, "permission denied"), ADA), /permission denied/);
  await assert.rejects(prepareSpot(failing(0, "The backend is not answering."), ADA), /not answering/);
  // What was last read stays on screen, with the reason beside it.
  assert.equal(getSpots().map?.spots?.length, 3);
  assert.equal(getSpots().mapError, "The backend is not answering.");
  assert.equal(getSpots().current?.mapId, mapId);
});

test("a map no finished run has named yet is empty, not broken", async () => {
  await begun();
  assert.equal((await prepareSpot(failing(404, "no such map"), ADA)).index, 1);
  assert.equal(getSpots().mapError, null);
});

test("a map that is read again clears the reason", async () => {
  const mapId = await begun();
  await assert.rejects(fetchMap(failing(500, "disk"), "ada", mapId));
  await fetchMap(withSpots([1]), "ada", mapId);
  assert.equal(getSpots().mapError, null);
});

test("a late answer about another map changes nothing", async () => {
  const old = await begun();
  await begun();
  await fetchMap(withSpots([1, 2]), "ada", old);
  assert.equal(getSpots().map, null);
});

test("a run is the spot that was on the screen when Start was pressed", async () => {
  // The map takes a while to read, and something else is picked meanwhile.
  const picked = [() => openMap({ ...ADA, mapId: "film-3-of-yesterday" }), () => setRedo({ index: 2, label: "centre" })];
  for (const pick of picked) {
    const mapId = await begun();
    let read = () => {};
    const slow = new Promise<void>((resolve) => (read = resolve));
    const spot = prepareSpot({ map: async (id) => (await slow, mapOf(id, [1, 2, 3])) }, ADA);
    pick();
    read();
    assert.deepEqual(await spot, { map_id: mapId, index: 4, label: "Spot 4" });
  }
});

/** A backend whose replies come when the test lets them, each with the map as
 *  it was when it was asked. */
function slowBackend() {
  const out: (() => void)[] = [];
  const left: number[] = [];
  const answer = (mapId: string) => {
    const now = { map_id: mapId, spots: [1, 2].map((index) => ({ index, excluded: left.includes(index) ? {} : null })) } as unknown as SpotMap;
    return new Promise<SpotMap>((resolve) => out.push(() => resolve(now)));
  };
  const editMap = (mapId: string, _: string, { file }: { file: string }) => (left.push(Number(file)), answer(mapId));
  return { api: { map: answer, editMap } as unknown as Parameters<typeof editSpot>[0], out };
}
const leftOut = () => getSpots().map?.spots?.filter((spot) => spot.excluded).map((spot) => spot.index);
const leaveOut = (file: number) => ({ file: String(file), action: "exclude" }) as unknown as Parameters<typeof editSpot>[3];
const arrived = () => new Promise<void>((resolve) => setImmediate(resolve));

test("a map read before a spot was left out does not bring it back", async () => {
  const mapId = await begun();
  const { api, out } = slowBackend();
  const read = fetchMap(api, "ada", mapId);
  const edit = editSpot(api, "ada", mapId, leaveOut(1));
  out[1]!();
  await edit;
  assert.deepEqual(leftOut(), [1]);
  out[0]!();
  await read;
  assert.deepEqual(leftOut(), [1]);
});

test("two spots left out one after the other are both out, whichever is answered first", async () => {
  for (const first of [0, 1]) {
    const mapId = await begun();
    const { api, out } = slowBackend();
    const edits = [editSpot(api, "ada", mapId, leaveOut(1)), editSpot(api, "ada", mapId, leaveOut(2))];
    out[first]!();
    await arrived();
    out[1 - first]!();
    await arrived();
    for (const answer of out.slice(2)) answer();
    await Promise.all(edits);
    assert.deepEqual(leftOut(), [1, 2]);
  }
});
