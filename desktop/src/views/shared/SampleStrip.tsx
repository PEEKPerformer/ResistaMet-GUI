// The strip of a view that does not have its own yet: the sample's name.

import { SampleField } from "../../frame";
import { runGoing } from "../../lib/runState";
import { useSession } from "../../state/session";
import { setSampleName, useUi } from "../../state/ui";

export function SampleStrip() {
  const { sampleName } = useUi();
  const going = runGoing(useSession().status);
  return (
    <fieldset disabled={going} style={{ padding: "12px 0" }}>
      <SampleField value={sampleName} onChange={setSampleName} />
    </fieldset>
  );
}
