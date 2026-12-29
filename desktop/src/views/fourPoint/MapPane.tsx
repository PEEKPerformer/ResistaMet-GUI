// The probe on the film: the drawing, where the next spot goes, and what is
// shown on it.

import { useMemo, useState } from "react";
import { useOutput } from "../../app/useOutput";
import { Drawing } from "../../frame";
import { Probe } from "../../instrument/circuit/Probe";
import { typed } from "../../instrument/circuit/probeLayout";
import { probeSpots } from "../../instrument/circuit/probeSpots";
import { circuitReport } from "../../instrument/circuit/report";
import { setting } from "../../instrument/plane/planeWords";
import { QUANTITIES, type Quantity } from "../../lib/map/figure";
import type { Point, Registration } from "../../lib/map/geometry";
import type { Pattern } from "../../lib/map/pattern";
import { edgeEffect } from "../../lib/map/spotPreflight";
import { touchThreshold } from "../../lib/outputState";
import { isOwnLimit } from "../../lib/reading";
import { setRegistration } from "../../state/mapPhoto";
import { setMapView, useMapView } from "../../state/mapView";
import { useRunFacts } from "../../state/runFacts";
import { useSession } from "../../state/session";
import { setPending } from "../../state/spots";
import { useReadableSample } from "../../state/samples";
import { goToField, Key, NumberField, Segmented, Select, Switch } from "../../ui";
import { RunReport } from "../shared/RunReport";
import { LeadTo } from "./LeadTo";
import { PhotoBar, type PhotoMode } from "./PhotoBar";
import type { FourPoint } from "./useFourPoint";
import type { SamplePhoto } from "./useSamplePhoto";
import styles from "./fourPoint.module.css";

const PATTERNS: readonly { value: Pattern; label: string }[] = [
  { value: "free", label: "Free" },
  { value: "five", label: "5 points" },
  { value: "nine", label: "9 points" },
];

/** Lower than this there is no film to see: a small window with More open. */
const DRAWING_MIN = 140;

interface Props {
  fp: FourPoint;
  photo: SamplePhoto;
  selected: number | null;
  onSelect: (index: number | null) => void;
}

export function MapPane({ fp, photo, selected, onSelect }: Props) {
  const { run, spots, at, outline, spacingMm, angleDeg, edgeWarnPct, measurement, check } = fp;
  const view = useMapView();
  const { status } = useSession();
  const { output } = useOutput();
  const sample = useReadableSample();
  const { report } = useRunFacts(run.running ? (status?.run_id ?? null) : null);
  const [options, setOptions] = useState(false);
  const [mode, setMode] = useState<PhotoMode>(null);
  const [points, setPoints] = useState<Point[]>([]);

  const shown = useMemo(
    () => probeSpots([...spots], view.quantity, edgeWarnPct, new Set(spots.filter((spot) => spot.excluded != null).map((spot) => spot.index))),
    [spots, view.quantity, edgeWarnPct],
  );
  // A place is in mm: it needs a film with a size, or a photograph with a scale.
  const scaled = outline !== null && (outline.shape !== "unbounded" || photo.photo?.calibrated === true);
  const placing = scaled && !run.locked && mode === null;
  const needsSize = !scaled && !run.locked;
  const place = (next: Point | null) => setPending(next && { x_mm: next.x, y_mm: next.y });

  const choosePattern = (pattern: Pattern) => {
    setMapView({ pattern });
    if (needsSize && pattern !== "free") goToField("Film");
  };

  const volts = typeof measurement.fpp_voltage_compliance === "number" ? Math.abs(measurement.fpp_voltage_compliance) : null;
  const hazardous = volts !== null && volts >= touchThreshold(measurement);
  const unread = output.state === "unconnected" || output.state === "elsewhere" || (output.state === "unknown" && !output.mayBeOn);
  const atLimit = run.running && sample?.mode === "four_point" && isOwnLimit(sample.compliance);
  const photoTool =
    photo.photo === null || mode === null
      ? null
      : mode === "align"
        ? ({ kind: "align", onMove: (registration: Registration) => setRegistration(registration) } as const)
        : ({ kind: "scale", points, onPoint: (p: Point) => setPoints((picked) => (picked.length >= 2 ? [p] : [...picked, p])) } as const);

  return (
    <>
      <div className={styles.places}>
        <Segmented look="quiet" label="Where the spots go" options={PATTERNS} value={view.pattern} disabled={run.locked} onChange={choosePattern} />
        <div className={styles.place} data-needs-size={needsSize} onClick={needsSize ? () => goToField("Film") : undefined}>
          <NumberField label="x, mm" value={at?.x ?? null} nullable disabled={!placing} figures={4} digits={3} placeholder="–" onChange={(x) => place(typed(at, "x", x))} />
          <NumberField label="y, mm" value={at?.y ?? null} nullable disabled={!placing} figures={4} digits={3} placeholder="–" onChange={(y) => place(typed(at, "y", y))} />
        </div>
        <span className={styles.tools}>
          <Key size="small" aria-expanded={options} onClick={() => setOptions(!options)}>
            Map
          </Key>
        </span>
      </div>
      {needsSize ? (
        <p className={styles.needs}>
          <LeadTo field="Film">{view.pattern === "free" ? "A place needs the film’s size" : `${PATTERNS.find(({ value }) => value === view.pattern)!.label} need the film’s size`}</LeadTo>
        </p>
      ) : null}
      {options ? (
        <div className={styles.options}>
          <Select
            label="Coloured by"
            options={(Object.keys(QUANTITIES) as Quantity[]).map((q) => ({ value: q, label: QUANTITIES[q].name }))}
            value={view.quantity}
            onChange={(quantity) => setMapView({ quantity: quantity as Quantity })}
          />
          <Segmented
            label="Labels"
            options={[
              { value: "none", label: "None" },
              { value: "value", label: "Values" },
              { value: "name", label: "Names" },
            ]}
            value={view.labels}
            onChange={(labels) => setMapView({ labels })}
          />
          <Switch label="Nearest-spot fill" checked={view.cells} onChange={(cells) => setMapView({ cells })} />
          <PhotoBar
            sample={photo}
            waiting={outline === null}
            locked={run.locked}
            mode={mode}
            onMode={(next) => {
              setPoints([]);
              setMode(next);
            }}
            points={points}
          />
        </div>
      ) : null}
      <Drawing
        draw={(area) => area.height < DRAWING_MIN ? null : (
          <Probe
            {...area}
            report={circuitReport(unread ? "unread" : output.state, report, atLimit)}
            outline={outline}
            spacingMm={spacingMm}
            angleDeg={angleDeg}
            position={at}
            edge={check.current ? edgeEffect(check.answer) : null}
            spots={shown}
            quantity={view.quantity}
            labels={view.labels}
            cells={view.cells}
            photo={photo.photo}
            photoTool={photoTool}
            selected={selected}
            onSelect={onSelect}
            {...(placing ? { onPosition: place, onAngle: (degrees: number) => run.onChange("fpp_array_angle_deg", degrees) } : {})}
            paused={status?.state === "paused"}
            hazard={hazardous ? setting(volts, "V") : null}
            limit={volts === null ? null : setting(volts, "V")}
          />
        )}
      />
      {run.running ? <RunReport mode="four_point" settings={measurement} /> : null}
    </>
  );
}
