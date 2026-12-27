// Said before Start: the voltage these settings can put on leads a person
// handles, and that the run will ask about it.

import type { Hazard } from "../../lib/api";
import { Notice } from "../../components/ui";

export function HazardNotice({ hazard }: { hazard: Hazard | null | undefined }) {
  if (!hazard?.hazardous) return null;
  return (
    <Notice tone="warn">
      {hazard.reason} = {hazard.voltage_v} V is at or above the {hazard.threshold_v} V touch-safety threshold. You will be asked to
      acknowledge before the output turns on.
    </Notice>
  );
}
