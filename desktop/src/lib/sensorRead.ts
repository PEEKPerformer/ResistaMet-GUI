// What the auxiliary sensor said, and which one it was that said it.

import type { SensorReadout } from "../generated/session";

export interface SensorRead {
  driver: string;
  address: string;
  readout: SensorReadout;
}

/** The last reading, if it is of this sensor: it can have been asked for before
 *  another was chosen, and come after. */
export const readAt = (last: SensorRead | null, driver: string, address: string): SensorReadout | null =>
  last !== null && last.driver === driver && last.address === address ? last.readout : null;
