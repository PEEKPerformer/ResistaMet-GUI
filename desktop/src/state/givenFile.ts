// A data file from anywhere on this PC, open in Results in place of a run of
// the record. A large one takes a while to read, and whoever has turned to
// something else by then is not taken back to it.

import type { RunDetail } from "../generated/results";
import type { ApiClient } from "../lib/api";
import { ReplyOrder } from "../lib/replyOrder.ts";
import { newStore, useStore } from "./store.ts";

const given = newStore<RunDetail | null>(null);
export const getGiven = given.get;
export const useGiven = () => useStore(given);

const order = new ReplyOrder();

export async function readGiven(api: Pick<ApiClient, "readGiven">, file: File): Promise<void> {
  const ticket = order.sent();
  const detail = await api.readGiven(file);
  if (order.isLast(ticket)) given.set(detail);
}

/** Something else is shown now, also in place of one that is being read. */
export function closeGiven(): void {
  order.sent();
  given.set(null);
}
