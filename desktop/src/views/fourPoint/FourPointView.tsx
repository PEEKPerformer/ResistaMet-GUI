// The four-point probe, built around spots: a spot is one placement of the
// probe and one run, a film is the map of its spots. The film's number or the
// running spot's stands left with the spots under it, and the probe on the
// film, to scale, right.

import { useEffect, useMemo, useRef, useState } from "react";
import { AskedStrip, TodaysSamples } from "../../frame";
import { fileName } from "../../lib/format";
import { askedOfSpot } from "../../lib/map/correctionWords";
import { useSession } from "../../state/session";
import { Notice } from "../../ui";
import { Stage } from "../shared/Stage";
import { useTodaysSamples } from "../shared/useTodaysSamples";
import { CurrentDecision } from "./CurrentDecision";
import { EarlierMapsList, useEarlierMaps } from "./EarlierMaps";
import { Film } from "./Film";
import { MapPane } from "./MapPane";
import { RunningSpot } from "./RunningSpot";
import { SpotsPanel } from "./SpotsPanel";
import { SpotStrip } from "./SpotStrip";
import { Step } from "./Step";
import { TwoSizes } from "./TwoSizes";
import { useFourPoint, type FourPoint } from "./useFourPoint";
import { useSamplePhoto } from "./useSamplePhoto";
import styles from "./fourPoint.module.css";

export function FourPointView() {
  const fp = useFourPoint();
  const { run, spots, owner, mapId, index } = fp;
  const { status, runs, lastRunEnded } = useSession();
  const [selected, setSelected] = useState<number | null>(null);
  // Another film's spot 3 is not this one's.
  useEffect(() => setSelected(null), [mapId]);

  const today = useTodaysSamples("four_point", fp.map);
  const taken = useMemo(() => today.samples.map((sample) => sample.name), [today.samples]);
  const photo = useSamplePhoto(fp);
  const maps = useEarlierMaps(owner, fp.map);
  const prompt = status?.pending_prompt?.kind === "fpp_current_decision" ? status.pending_prompt : null;
  const strip = useStartInReach(run.running, lastRunEnded?.runId ?? null);
  const path = runs.going?.path ?? status?.path ?? null;

  return (
    <Stage
      split="even"
      // A test's result is of the film that was measured, not of the next one.
      done={run.own && lastRunEnded?.ok === true && spots.length > 0}
      ownsPrompt="fpp_current_decision"
      pane={<MapPane fp={fp} photo={photo} selected={selected} onSelect={setSelected} />}
      strip={
        run.running ? (
          <AskedStrip asked={run.panel.values === null ? ["not seen by this window"] : askedOfSpot(fp.measurement, fp.foundCurrent)} file={fileName(path)} />
        ) : (
          <SpotStrip ref={strip} fp={fp} />
        )
      }
    >
      <div className={styles.film}>
        {run.commands.error ? <Notice tone="alarm" title={run.commands.error} /> : null}
        {fp.sizes ? <TwoSizes sizes={fp.sizes} onSize={fp.onSize} /> : null}
        {prompt ? <CurrentDecision key={prompt.prompt_id} prompt={prompt} spot={index} /> : run.running ? <RunningSpot fp={fp} /> : <Film fp={fp} />}
        {spots.length === 0 && !run.running ? (
          <Before fp={fp} maps={maps} today={today} />
        ) : (
          <SpotsPanel fp={fp} photo={photo.photo} maps={maps} selected={selected} onSelect={setSelected} />
        )}
      </div>
      <Step fp={fp} taken={taken} />
    </Stage>
  );
}

/** Before a film's first spot: its earlier maps, and what else was measured
 *  today. */
function Before({ fp, maps, today }: { fp: FourPoint; maps: ReturnType<typeof useEarlierMaps>; today: ReturnType<typeof useTodaysSamples> }) {
  return (
    <div className={styles.before}>
      {fp.owner !== null && (maps.entries.length > 0 || maps.problem !== null) ? <EarlierMapsList maps={maps} owner={fp.owner} current={fp.mapId} locked={fp.run.locked} /> : null}
      <TodaysSamples title={fp.run.test?.definition.headline ?? "Films"} {...today} />
    </div>
  );
}

/** Enter starts the next spot: once for each run that is over, Start gets the
 *  focus, unless somebody is typing. */
function useStartInReach(running: boolean, ended: string | null) {
  const strip = useRef<HTMLDivElement>(null);
  // What ended before the view was opened is not news.
  const seen = useRef(ended);
  useEffect(() => {
    if (running || ended === null || seen.current === ended) return;
    seen.current = ended;
    const at = document.activeElement;
    if (at !== null && at !== document.body && !(at instanceof HTMLButtonElement)) return;
    strip.current?.querySelector<HTMLButtonElement>("button[type=submit]")?.focus({ preventScroll: true });
  }, [running, ended]);
  return strip;
}
