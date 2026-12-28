// The display before a run: the plane with what is asked for drawn on it, or
// its words alone where the window is too low for a plane.

import { useOutput } from "../../app/useOutput";
import { Drawing } from "../../frame";
import { envelopeOf } from "../../instrument/plane/envelope";
import type { Ask } from "../../instrument/plane/operating";
import { Plane } from "../../instrument/plane/Plane";
import { askWords, type LastRun } from "../../instrument/plane/planeWords";
import type { InstrumentInfo } from "../../lib/api";
import { touchThreshold } from "../../lib/outputState";
import { useSession } from "../../state/session";
import { Reason } from "../../ui";
import styles from "./AskedPlane.module.css";
import { TerminalsSwitch } from "./TerminalsSwitch";
import type { Run } from "./useRun";

/** Lower than this the plane's words would run into its axes: a small window
 *  with More open. */
const PLANE_MIN = 260;

export function AskedPlane({ ask, last, run }: { ask: Ask | null; last: LastRun | null; run: Run }) {
  const { instrument } = useSession();
  const { output } = useOutput();
  return (
    <>
      <TerminalsSwitch run={run} />
      <Drawing
        draw={(size) =>
          size.height < PLANE_MIN ? (
            <InWords ask={ask} limits={instrument} last={last} />
          ) : (
            <Plane
              face="large"
              {...size}
              limits={instrument}
              ask={ask}
              reported={{ source: false, limit: false }}
              // On is another mode's run: nothing of this one's is live.
              output={output.state === "off" ? "off" : "unknown"}
              reading={null}
              hazardV={touchThreshold(run.resolved?.settings.measurement ?? null)}
              last={last}
            />
          )
        }
      />
    </>
  );
}

function InWords({ ask, limits, last }: { ask: Ask | null; limits: InstrumentInfo | null; last: LastRun | null }) {
  if (ask === null) return null;
  const { head, lines } = askWords(ask, envelopeOf(limits), last);
  return (
    <div className={styles.words}>
      <p className={styles.head}>{head.join(" ")}</p>
      {lines.map(({ text, attention }, i) => {
        const said = text.map((part) => (typeof part === "string" ? part : part.strong)).join("");
        return attention ? <Reason key={i}>{said}</Reason> : <p key={i}>{said}</p>;
      })}
    </div>
  );
}
