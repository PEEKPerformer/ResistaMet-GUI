import { test } from "node:test";
import assert from "node:assert/strict";
import { addPhoto, followMap, getMapPhoto, removePhoto } from "./mapPhoto.ts";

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
