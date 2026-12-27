// Said before Start: the voltage these settings can put on leads a person
// handles, and whether the run will ask about it.

import { Notice } from "../../components/ui";
import type { Resolved } from "../../lib/api";
import { hazardText } from "../../lib/hazardText";

export function HazardNotice({ resolved }: { resolved: Resolved | null }) {
  const text = resolved && hazardText(resolved.hazard, resolved.settings.measurement ?? {}, Date.now());
  return text ? <Notice tone="warn">{text}</Notice> : null;
}
