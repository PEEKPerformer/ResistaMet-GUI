// The spots of a film one under the other: Rs, how far each is from the mean,
// how its readings are spread, and what the edge does to it.

import type { MapSpot } from "../../generated/maps";
import { rangeLabels } from "../../instrument/circuit/probeSpots";
import { toSignificant } from "../../lib/format";
import { inkOn, resistanceRamp, colorScale } from "../../lib/map/colormap";
import { signedOrNull } from "../../lib/map/correctionWords";
import { edgeError } from "../../lib/map/figure";
import { readout } from "../../lib/readout";
import type { Readings } from "../../state/spotReadings";
import { Table, type Column } from "../../ui";
import { endWords } from "./Film";
import { MiniHistogram, sharedScale } from "./MiniHistogram";
import styles from "./fourPoint.module.css";

export interface LiveSpot {
  index: number;
  readings: readonly number[];
  mean: number | null;
  u: number | null;
  rsd: number | null;
}

interface Row {
  index: number;
  /** Null for the spot being measured, unless it is measured again. */
  spot: MapSpot | null;
  live: LiveSpot | null;
}

interface Props {
  spots: readonly MapSpot[];
  live: LiveSpot | null;
  readings: Readings;
  edgeWarnPct: number;
  selected: number | null;
  onSelect: (index: number | null) => void;
}

const ACCEPTED = new Set(["target_samples", "completed", "duration", "user_stop"]);

export function SpotTable({ spots, live, readings, edgeWarnPct, selected, onSelect }: Props) {
  const rows: Row[] = spots.map((spot) => ({ index: spot.index, spot, live: live?.index === spot.index ? live : null }));
  if (live && !rows.some((row) => row.live)) rows.push({ index: live.index, spot: null, live });
  const counted = spots.filter((spot) => spot.excluded == null);
  const scale = sharedScale([...counted.flatMap((spot) => readings.get(spot.file) ?? []).map((value) => [value]), ...(live ? [live.readings] : [])]);
  const colors = colorScale(counted.map((spot) => spot.stats.rs.mean), resistanceRamp);
  const ends = scale ? rangeLabels(scale.min, scale.max, "Ω/sq") : null;

  const columns: Column<Row>[] = [
    {
      id: "spot",
      head: "Spot",
      text: true,
      cell: ({ index, spot, live: running }) => {
        const out = running === null && spot?.excluded != null;
        const color = running || out || spot === null ? undefined : colors.color(spot.stats.rs.mean);
        return (
          <span className={styles.chip} data-out={out} data-live={running !== null} style={color ? { background: color, color: inkOn(color) } : undefined}>
            {index}
          </span>
        );
      },
    },
    {
      id: "rs",
      head: "Rs,\u00a0Ω/sq",
      cell: ({ spot, live: running }) => {
        const [mean, u] = running ? [running.mean, running.u] : [spot?.stats.rs.mean ?? null, spot?.stats.rs.u_total];
        const { sure, doubtful, uncertainty, unit } = readout({ value: mean, u }, "Ω/sq", 4);
        return (
          <span className={styles.rs}>
            {sure}
            <i>{doubtful}</i>
            {uncertainty === null ? null : <small> ± {uncertainty}</small>}
            {unit === "Ω/sq" || unit === "" ? null : <small> {unit.replace("Ω/sq", "")}</small>}
          </span>
        );
      },
    },
    { id: "from", head: "From mean", cell: ({ spot, live: running }) => (running ? "" : (signedOrNull(spot?.from_mean) ?? "")) },
    {
      id: "sd",
      head: "SD",
      minor: true,
      cell: ({ spot, live: running }) => {
        const rsd = running ? running.rsd : spot?.stats.rs.rsd_pct;
        return typeof rsd === "number" ? `${toSignificant(rsd, 2)} %` : "";
      },
    },
    {
      id: "readings",
      head: ends ? `Readings, ${ends.low}\u00a0to\u00a0${ends.high}` : "Readings",
      text: true,
      cell: ({ spot, live: running }) => {
        if (running === null && spot?.excluded) return <em className={styles.why}>{spot.excluded.reason}</em>;
        const own = running ? running.readings : (readings.get(spot!.file) ?? null);
        const mean = running ? running.mean : (spot?.stats.rs.mean ?? null);
        return scale && own && own.length > 0 ? <MiniHistogram readings={own} mean={mean} scale={scale} live={running !== null} /> : null;
      },
    },
    {
      id: "edge",
      head: "Edge effect",
      cell: ({ spot }) => {
        const error = spot === null ? null : edgeError(spot);
        return <span data-mark={error !== null && Math.abs(error) * 100 > edgeWarnPct}>{signedOrNull(error) ?? "–"}</span>;
      },
    },
    { id: "n", head: "n", cell: ({ spot, live: running }) => running?.readings.length ?? <Count spot={spot!} /> },
  ];

  return (
    <Table
      label="Spots"
      columns={columns}
      rows={rows}
      rowKey={({ index }) => String(index)}
      selected={selected === null ? undefined : String(selected)}
      onSelect={({ index }) => onSelect(index === selected ? null : index)}
      excluded={({ spot, live: running }) => running === null && spot?.excluded != null}
    />
  );
}

/** How many readings; a run that did not end as planned is marked. */
function Count({ spot }: { spot: MapSpot }) {
  const reason = spot.stats.end_reason;
  const early = reason != null && !ACCEPTED.has(reason);
  return early ? (
    <span className={styles.early}>
      {spot.stats.n}
      {endWords(reason)}
    </span>
  ) : (
    spot.stats.n
  );
}
