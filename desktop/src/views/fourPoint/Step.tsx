// What the hands do now. In large type at the foot of the display, for
// somebody who stands at the probe and not at the screen.

import type { ReactNode } from "react";
import { useOutput } from "../../app/useOutput";
import { positionWords } from "../../instrument/circuit/probeSpots";
import { nextSample } from "../../lib/nextSample";
import { useSession } from "../../state/session";
import { setSampleName } from "../../state/ui";
import { Key, Shortened } from "../../ui";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

export function Step({ fp, taken }: { fp: FourPoint; taken: readonly string[] }) {
  const { output } = useOutput();
  const { lastRunEnded } = useSession();
  const { run, state, at, angleDeg, index, suggested, patternDone, spots } = fp;
  if (run.running) {
    return (
      <Line now={output.state === "off" ? "Probe down, output off" : "Leave the probe down"}>
        {at === null ? null : positionWords(at, angleDeg)}
      </Line>
    );
  }
  const where = at === null ? "anywhere" : `at ${positionWords(at, angleDeg)}`;
  const next = state.redo ? `Spot ${index} again, ${where}` : `Spot ${index}${suggested ? `, ${suggested.number} of ${suggested.of}` : ""}, ${where}`;
  // Only a run this window saw end has a probe to lift, and only an output
  // that was read back off makes it safe to.
  const ended = lastRunEnded !== null && run.own;
  if (ended && output.state === "off" && output.readBack !== null) {
    return (
      <Line now="Output is off. Lift the probe." action={<NextFilm fp={fp} taken={taken} />}>
        {patternDone && state.pending === null ? "Every place of the pattern has its spot." : `Next: ${next}`}
      </Line>
    );
  }
  // On without a run: the leads are being measured.
  if (output.state === "on" || (output.state === "unknown" && output.mayBeOn) || (output.state === "elsewhere" && output.on)) return null;
  return (
    <Line now={spots.length === 0 && at === null ? "Put the probe on the film" : next} action={<NextFilm fp={fp} taken={taken} />}>
      {null}
    </Line>
  );
}

/** On to the film after this one, by the name that follows. */
function NextFilm({ fp, taken }: { fp: FourPoint; taken: readonly string[] }) {
  const following = nextSample(fp.owner?.sample ?? "", taken);
  return fp.spots.length > 0 && following !== "" ? (
    <Key aria-label={`Next film: ${following}`} onClick={() => setSampleName(following)}>
      Next film: <Shortened>{following}</Shortened>
    </Key>
  ) : null;
}

function Line({ now, children, action }: { now: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className={styles.step}>
      <p role="status">
        <b>{now}</b>
        {children ? <span>{children}</span> : null}
      </p>
      {action}
    </div>
  );
}
