// The spots of the film: as a table, beside each other, or one spot's readings
// in full; and the other maps of the same film.

import { useMemo } from "react";
import { useApi } from "../../app/AppContext";
import { Histogram } from "../../components/plot/Histogram";
import { SpotChart } from "../../components/plot/SpotChart";
import { PlotBar } from "../../frame";
import type { FigurePhoto } from "../../lib/map/figure";
import type { Quantity } from "../../lib/plot/distribution";
import { setMapView, useMapView, type SpotsAs } from "../../state/mapView";
import { useRunFacts } from "../../state/runFacts";
import { getSeries, useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";
import { useSpotReadings } from "../../state/spotReadings";
import { Key, Reason, Segmented } from "../../ui";
import { useResultFile } from "../shared/useResultFile";
import { EarlierMapsList, type EarlierMaps } from "./EarlierMaps";
import { filmText } from "./Film";
import { SpotActions } from "./SpotActions";
import { SpotTable, type LiveSpot } from "./SpotTable";
import type { FourPoint } from "./useFourPoint";
import { useMapExport, type Exported } from "./useMapExport";
import styles from "./fourPoint.module.css";

const RS: Quantity = { label: "Rs", unit: "Ω/sq", color: "r" };

const VIEWS: readonly { value: SpotsAs; label: string }[] = [
  { value: "table", label: "Table" },
  { value: "chart", label: "Chart" },
  { value: "readings", label: "Readings" },
  { value: "maps", label: "Maps" },
];

interface Props {
  fp: FourPoint;
  photo: FigurePhoto | null;
  maps: EarlierMaps;
  selected: number | null;
  onSelect: (index: number | null) => void;
}

export function SpotsPanel({ fp, photo, maps, selected, onSelect }: Props) {
  const api = useApi();
  const { spotsAs } = useMapView();
  const { spots, mapId, map, owner, run, state } = fp;
  const readings = useSpotReadings(api, mapId, owner?.user ?? null, spots.map((spot) => spot.file));
  const live = useLiveSpot(fp);
  const exported = useMapExport(fp, photo);
  const file = useResultFile(state.lastSpot?.path ?? null);
  const text = filmText(fp);
  const picked = spots.find((spot) => spot.index === selected) ?? null;
  if (owner === null) return null;

  // Whose readings: the one being measured, the one picked, or the last.
  const newest = [...spots].sort((a, b) => (a.started_at ?? "").localeCompare(b.started_at ?? "")).at(-1) ?? null;
  const of = picked ?? newest;
  const counted = spots.filter((spot) => spot.excluded == null);
  const about = { sample: owner.sample, operator: owner.user, startedAt: null };
  return (
    <section className={styles.panel} aria-label="Spots">
      <PlotBar>
        <Segmented look="quiet" label="Spots shown as" options={VIEWS} value={spotsAs} onChange={(as) => setMapView({ spotsAs: as })} />
        <span className={styles.tools}>
          {text === null ? null : (
            <Key size="small" onClick={() => file.copy(text)}>
              {file.copied ? "Copied" : "Copy"}
            </Key>
          )}
          <Key size="small" disabled={spots.length === 0 || exported.result?.state === "busy"} onClick={() => void exported.run()}>
            Export
          </Key>
        </span>
      </PlotBar>
      {state.mapError ? <Reason>{state.mapError}</Reason> : null}
      {file.problem ? <Reason>{file.problem}</Reason> : null}
      <SavedLine result={exported.result} onSeen={exported.clear} />
      {spotsAs === "maps" ? (
        <div className={styles.scroll}>
          <EarlierMapsList maps={maps} owner={owner} current={mapId} locked={run.locked} />
        </div>
      ) : spotsAs === "table" ? (
        <div className={styles.scroll}>
          <SpotTable spots={spots} live={live} readings={readings} edgeWarnPct={fp.edgeWarnPct} selected={selected} onSelect={onSelect} />
        </div>
      ) : (
        <div className={styles.plot}>
          {spotsAs === "chart" ? (
            <SpotChart
              spots={counted.map((spot) => ({ label: spot.label.replace(/^Spot /, ""), value: spot.stats.rs.mean ?? null, u: spot.stats.rs.u_total ?? null }))}
              quantity={RS}
              mean={map?.rs.mean ?? null}
              about={{ ...about, mode: "Rs, spot to spot" }}
            />
          ) : (
            <Histogram
              values={live ? [...live.readings] : of ? (readings.get(of.file) ?? []) : []}
              quantity={RS}
              mean={live ? live.mean : (of?.stats.rs.mean ?? null)}
              about={{ ...about, mode: `Readings of spot ${live?.index ?? of?.index ?? ""}` }}
            />
          )}
        </div>
      )}
      {picked && spotsAs !== "maps" ? <SpotActions key={picked.file} fp={fp} spot={picked} onDone={() => onSelect(null)} /> : null}
    </section>
  );
}

function SavedLine({ result, onSeen }: { result: Exported | null; onSeen: () => void }) {
  if (result === null || result.state === "busy") return null;
  if (result.state === "failed") {
    return <Reason>Not exported: {result.reason}{result.saved.length > 0 ? ` Saved before that: ${result.saved.join(", ")}.` : ""}</Reason>;
  }
  return (
    <div className={styles.saved}>
      <p role="status">
        Saved in <b>{result.folder}</b>: {result.files.join(", ")}
      </p>
      <Key size="small" onClick={onSeen}>
        Seen
      </Key>
    </div>
  );
}

/** The spot being measured, a few times a second. */
function useLiveSpot({ run, index }: FourPoint): LiveSpot | null {
  const { status } = useSession();
  const sample = useReadableSample();
  const { statistics } = useRunFacts(status?.run_id ?? null);
  return useMemo(() => {
    if (!run.running) return null;
    const series = getSeries();
    const readings = series.mode === "four_point" ? (series.values.derived_rs ?? []).filter(Number.isFinite) : [];
    const rs = statistics?.rs;
    return { index, readings, mean: rs?.mean ?? null, u: rs?.u_total ?? null, rsd: rs?.rsd_pct ?? null };
    // `sample` is what says that the series has grown.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run.running, index, sample, statistics]);
}
