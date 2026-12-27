// The display with no run of its mode going: the plane with what the next run
// asks for, or the result of the one just finished. Beside it, today's samples.

import { TodaysSamples } from "../../frame";
import { askFor } from "../../instrument/plane/fromBackend";
import { HEADLINE, QUANTITY, type TimedMode } from "../../lib/continuous/reading";
import { offTheTab } from "../../lib/issueText";
import type { Ended } from "../../state/session";
import { Notice } from "../../ui";
import { AskedPlane } from "../shared/AskedPlane";
import { Stage } from "../shared/Stage";
import type { Run } from "../shared/useRun";
import { useNextSample } from "../shared/useNextSample";
import type { TodaysFeed } from "../shared/useTodaysSamples";
import { Done } from "./Done";
import { TimedStrip } from "./TimedStrip";
import { useLastRun } from "./useLastRun";

interface Props {
  mode: TimedMode;
  run: Run;
  today: TodaysFeed;
  /** The run whose result stands on the display. */
  ended: Ended | null;
  onPutAway: () => void;
}

export function Idle({ mode, run, today, ended, onPutAway }: Props) {
  const after = useNextSample(today);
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

function Ready({ mode, run }: Pick<Props, "mode" | "run">) {
  const last = useLastRun(mode);
  const { overrides, resolved } = run;
  // The rate is spoken of beside Start, and a null that is not used with the
  // null in the strip; what is left has no place there.
  const remarks = [
    ...offTheTab(mode, resolved?.issues ?? []).filter((issue) => issue.severity === "warning"),
    ...(resolved?.warnings ?? []).filter(({ keys }) => !keys.includes("sampling_rate") && !keys.includes("res_cable_null")),
  ];
  return (
    <>
      {remarks.map((remark) => (
        <Notice key={remark.message} tone="attention" title={remark.message} />
      ))}
      <AskedPlane ask={askFor(mode, overrides)} last={last} run={run} />
    </>
  );
}
