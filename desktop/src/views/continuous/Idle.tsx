// The display with no run of its mode going: the plane with what the next run
// asks for, or the result of the one just finished. Beside it, today's samples.

import { Drawing, TodaysSamples } from "../../frame";
import { useOutput } from "../../app/useOutput";
import { askFor } from "../../instrument/plane/fromBackend";
import { envelopeOf } from "../../instrument/plane/envelope";
import type { Ask } from "../../instrument/plane/operating";
import { Plane } from "../../instrument/plane/Plane";
import { askWords, type LastRun } from "../../instrument/plane/planeWords";
import type { InstrumentInfo } from "../../lib/api";
import { HEADLINE, QUANTITY, type TimedMode } from "../../lib/continuous/reading";
import { offTheTab } from "../../lib/issueText";
import { touchThreshold } from "../../lib/outputState";
import { useSession, type SessionSnapshot } from "../../state/session";
import { Notice, Reason } from "../../ui";
import { Stage } from "../shared/Stage";
import type { Run } from "../shared/useRun";
import { useNextSample } from "../shared/useNextSample";
import type { TodaysFeed } from "../shared/useTodaysSamples";
import { Done } from "./Done";
import { TimedStrip } from "./TimedStrip";
import { useLastRun } from "./useLastRun";
import styles from "./continuous.module.css";

export type Ended = NonNullable<SessionSnapshot["lastRunEnded"]>;

interface Props {
  mode: TimedMode;
  run: Run;
  today: TodaysFeed;
  /** The run whose result stands on the display. */
  ended: Ended | null;
  onPutAway: () => void;
}

export function Idle({ mode, run, today, ended, onPutAway }: Props) {
  const after = useNextSample(today.samples.map((sample) => sample.name));
  const measured = ended !== null && ended.ok;
  // What is asked changes, so the plane has to be seen again.
  const onChange = (key: string, value: unknown) => {
    onPutAway();
    run.onChange(key, value);
  };
  const reset = () => {
    onPutAway();
    run.reset();
  };
  return (
    <Stage
      done={measured}
      pane={<TodaysSamples title={run.test?.definition.headline ?? QUANTITY[HEADLINE[mode]].title} {...today} current={measured ? today.current : undefined} />}
      strip={<TimedStrip mode={mode} run={{ ...run, onChange, reset }} after={measured ? after : null} />}
    >
      {run.commands.error ? <Notice tone="alarm" title={run.commands.error} /> : null}
      {measured ? <Done mode={mode} ended={ended} onPutAway={onPutAway} /> : <Ready mode={mode} run={run} />}
    </Stage>
  );
}

/** Lower than this the plane's words would run into its axes: a small window
 *  with More open. */
const PLANE_MIN = 260;

function AskedInWords({ ask, limits, last }: { ask: Ask | null; limits: InstrumentInfo | null; last: LastRun | null }) {
  if (ask === null) return null;
  const { head, lines } = askWords(ask, envelopeOf(limits), last);
  return (
    <div className={styles.words}>
      <p className={styles.wordsHead}>{head.join(" ")}</p>
      {lines.map(({ text, attention }, i) => {
        const said = text.map((part) => (typeof part === "string" ? part : part.strong)).join("");
        return attention ? <Reason key={i}>{said}</Reason> : <p key={i}>{said}</p>;
      })}
    </div>
  );
}

function Ready({ mode, run }: Pick<Props, "mode" | "run">) {
  const { instrument } = useSession();
  const { output } = useOutput();
  const last = useLastRun(mode);
  const { overrides, resolved } = run;
  const ask = askFor(mode, overrides);
  // The rate is spoken of beside Start; what is left has no place there.
  const remarks = [
    ...offTheTab(mode, resolved?.issues ?? []).filter((issue) => issue.severity === "warning"),
    ...(resolved?.warnings ?? []).filter((warning) => !warning.keys.includes("sampling_rate")),
  ];
  return (
    <>
      {remarks.map((remark) => (
        <Notice key={remark.message} tone="attention" title={remark.message} />
      ))}
      <Drawing
        draw={(size) =>
          size.height < PLANE_MIN ? (
            <AskedInWords ask={ask} limits={instrument} last={last} />
          ) : (
            <Plane
              face="large"
              {...size}
              limits={instrument}
              ask={ask}
              reported={{ source: false, limit: false }}
              // On is another mode's run: nothing of this one's is live.
              output={output.state === "on" ? "unknown" : output.state}
              reading={null}
              hazardV={touchThreshold(resolved?.settings.measurement ?? null)}
              last={last}
            />
          )
        }
      />
    </>
  );
}
