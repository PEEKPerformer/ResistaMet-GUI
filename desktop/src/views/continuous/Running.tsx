// The display while a run of a timed mode goes: the number, its statistics and
// its trace, with the instrument beside it. A long log gives the instrument's
// place to the trace.

import { useMemo } from "react";
import { AskedStrip, Caption } from "../../frame";
import { useNow } from "../../app/useNow";
import { askFor } from "../../instrument/plane/fromBackend";
import { contactOf } from "../../lib/contact";
import { figuresOf } from "../../lib/continuous/figures";
import { HEADLINE, QUANTITY, readingOf, type TimedMode } from "../../lib/continuous/reading";
import { askedWords, isLongLog, limitWords, readingNote, setUpNote } from "../../lib/continuous/words";
import { fileName } from "../../lib/format";
import { endsAfter } from "../../lib/namedTest";
import type { Overrides } from "../../lib/overridesModel";
import { useRunFacts } from "../../state/runFacts";
import { useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { useRemembered } from "../../components/plot/useRemembered";
import { Key, Notice, Readout, Stat, Stats } from "../../ui";
import { Stage } from "../shared/Stage";
import type { Run } from "../shared/useRun";
import { RunPane } from "./RunPane";
import { Trace } from "./Trace";
import styles from "./continuous.module.css";

interface Props {
  mode: TimedMode;
  run: Run;
}

const UNSEEN: Overrides = {};

export function Running({ mode, run }: Props) {
  // Null when this window did not see the run start.
  const seen = run.panel.values;
  const settings = seen ?? UNSEEN;
  const session = useSession();
  const { status, gap, log, runs } = session;
  const runId = status?.run_id ?? null;
  const latest = useReadableSample();
  // A run's first reading is its own: until then there is no number here.
  const sample = latest !== null && latest.mode === mode ? latest : null;
  const facts = useRunFacts(runId);
  const contact = contactOf(session);
  const now = useNow(sample === null || contact !== "live");
  const ask = useMemo(() => askFor(mode, settings), [mode, settings]);
  const [pane, setPane] = useRemembered<{ run: string | null; shown: boolean }>(`pane ${mode}`, { run: null, shown: true });
  const shown = pane.run === runId ? pane.shown : !isLongLog(mode, settings);

  const headline = HEADLINE[mode];
  const { title, unit } = QUANTITY[headline];
  // Nobody knows what holds the source once readings stop coming.
  const held = sample && contact === "live" ? limitWords(mode, ask, sample) : null;
  const settle = typeof settings.settling_time === "number" ? settings.settling_time : 0;
  const path = runs.going?.path ?? status?.path ?? null;
  return (
    <Stage
      pane={shown ? <RunPane mode={mode} settings={settings} ask={ask} sample={sample} facts={facts} paused={status?.state === "paused"} live={contact === "live"} /> : null}
      strip={<AskedStrip asked={seen === null ? ["not seen by this window"] : askedWords(mode, settings, run.test && endsAfter(run.test.definition, run.test.inputs))} file={fileName(path)} />}
    >
      <Caption
        title={title}
        note={sample ? readingNote({ mode, sample, paused: status?.state === "paused", gap, staleS: contact === "live" ? null : (now - sample.receivedAt) / 1000, settings }) : setUpNote(log, settle, now)}
      />
      <Readout reading={readingOf(headline, mode, sample)} unit={unit} state={contact === "live" ? "live" : contact === "lost" ? "lost" : "past"} />
      <div className={styles.figures} data-live={contact === "live"}>
        <Stats>
          {figuresOf(facts.statistics?.[headline], unit).map((figure) => (
            <Stat key={figure.label} {...figure} />
          ))}
        </Stats>
      </div>
      {held ? (
        <Notice tone="attention" title={held.title}>
          {held.meaning}
        </Notice>
      ) : null}
      <Trace
        mode={mode}
        aux={facts.aux}
        long={isLongLog(mode, settings)}
        trail={
          <Key size="small" aria-pressed={shown} onClick={() => setPane({ run: runId, shown: !shown })}>
            Instrument
          </Key>
        }
      />
    </Stage>
  );
}
