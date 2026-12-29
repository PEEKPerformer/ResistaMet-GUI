// Choosing who is measuring. The backend is told first, since it makes the
// profile of a new one, and its settings can be on a network drive.

import type { ApiClient } from "../lib/api";
import { ReplyOrder } from "../lib/replyOrder.ts";
import { setUsername } from "./ui.ts";

const order = new ReplyOrder();

/** Whether they are the operator now: not when another was chosen meanwhile, or
 *  the question was closed. */
export async function chooseOperator(api: Pick<ApiClient, "addUser">, name: string): Promise<boolean> {
  const ticket = order.sent();
  await api.addUser(name);
  if (!order.isLast(ticket)) return false;
  setUsername(name);
  return true;
}

/** The question was closed: it stays who it is. */
export function keepOperator(): void {
  order.sent();
}
