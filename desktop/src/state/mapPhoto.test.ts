import { test } from "node:test";
import assert from "node:assert/strict";
import { addPhoto, followMap, getMapPhoto, removePhoto, setPhotoBackend, setRegistration } from "./mapPhoto.ts";

/** The pictures the window is decoding, each ready when the test says so. */
const decoding: (() => void)[] = [];
globalThis.Image = class {
  naturalWidth = 800;
  naturalHeight = 600;
  onload = () => {};
  set src(_: string) {
    decoding.push(() => this.onload());
  }
} as unknown as typeof Image;

const picture = (name: string) => new File([name], name, { type: "image/jpeg" });
const shown = () => getMapPhoto().photo?.name ?? null;

function begin(mapId: string): void {
  removePhoto();
  followMap(mapId, false);
  decoding.length = 0;
}

test("a photograph that was being read when another film was chosen is not put on that one", async () => {
  begin("film-1");
  const read = addPhoto(picture("film 1.jpg"), null);
  followMap("film-2", false);
  decoding[0]!();
  await read;
  assert.equal(shown(), null);
});

test("of two photographs the one picked last is shown", async () => {
  begin("film-1");
  const large = addPhoto(picture("large.jpg"), null);
  const small = addPhoto(picture("small.jpg"), null);
  decoding[1]!();
  await small;
  decoding[0]!();
  await large;
  assert.equal(shown(), "small.jpg");
});

test("a photograph moved just before another film is chosen is stored where it was put", async () => {
  begin("film-1");
  const placed: unknown[] = [];
  const api = {
    putMapImage: async () => ({ sha256: "abc" }),
    putMapRegistration: async (mapId: string, user: string, { centre_x_mm }: { centre_x_mm: number }) => void placed.push([mapId, user, centre_x_mm]),
  } as unknown as NonNullable<Parameters<typeof setPhotoBackend>[0]>["api"];
  setPhotoBackend({ api, user: "Ada" });
  const read = addPhoto(picture("film 1.jpg"), null);
  decoding[0]!();
  await read;
  await new Promise((resolve) => setTimeout(resolve));
  setRegistration({ centreXmm: 3 });
  // The next operator's film: theirs is told before the map is another.
  setPhotoBackend({ api, user: "Ben" });
  followMap("film-2", false);
  setPhotoBackend(null);
  assert.deepEqual(placed, [["film-1", "Ada", 0], ["film-1", "Ada", 3]]);
});
