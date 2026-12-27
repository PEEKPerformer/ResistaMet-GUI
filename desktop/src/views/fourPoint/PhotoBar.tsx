// A photograph of the film under the map: add one, lay it under the outline,
// or give it a scale when the film has no size.

import { useRef } from "react";
import { calibratedScale, initialRegistration, type Point } from "../../lib/map/geometry";
import { addPhoto, removePhoto, replaceStoredPhoto, setRegistration } from "../../state/mapPhoto";
import { setMapView, useMapView } from "../../state/mapView";
import { setPending } from "../../state/spots";
import { Key, NumberField, Reason, Switch } from "../../ui";
import type { SamplePhoto } from "./useSamplePhoto";
import styles from "./fourPoint.module.css";

export type PhotoMode = null | "align" | "scale";

interface Props {
  sample: SamplePhoto;
  /** The film's size is asked for and not entered: nothing to lay it under. */
  waiting: boolean;
  locked: boolean;
  mode: PhotoMode;
  onMode: (mode: PhotoMode) => void;
  points: readonly Point[];
}

export function PhotoBar({ sample, waiting, locked, mode, onMode, points }: Props) {
  const { state, halfExtents } = sample;
  const { photo, stored, error, server, notice } = state;
  const { exportPhoto } = useMapView();
  const file = useRef<HTMLInputElement>(null);

  const applyScale = (mm: number | null) => {
    if (photo === null || points.length !== 2 || mm === null) return;
    const mmPerPx = calibratedScale(photo.registration, points[0]!, points[1]!, mm);
    if (mmPerPx === null) return;
    setRegistration({ mmPerPx }, true);
    // A place is in mm: under the new scale it is another one.
    setPending(null);
    onMode(null);
  };

  return (
    <div className={styles.photo} role="group" aria-label="Photograph">
      <input
        ref={file}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          const chosen = e.target.files?.[0];
          e.target.value = "";
          if (chosen) void addPhoto(chosen, halfExtents);
        }}
      />
      <Key size="small" disabled={waiting || locked} onClick={() => file.current?.click()}>
        {photo ? "Another photo" : "Add photo"}
      </Key>
      {photo && halfExtents ? (
        <Key size="small" disabled={locked} aria-pressed={mode === "align"} onClick={() => onMode(mode === "align" ? null : "align")}>
          {mode === "align" ? "Done" : "Align"}
        </Key>
      ) : null}
      {photo && !halfExtents ? (
        <Key size="small" disabled={locked} aria-pressed={mode === "scale"} onClick={() => onMode(mode === "scale" ? null : "scale")}>
          {mode === "scale" ? "Cancel" : "Set scale"}
        </Key>
      ) : null}
      {photo ? (
        <>
          <Key size="small" disabled={locked} onClick={removePhoto}>
            Remove
          </Key>
          <Switch label="In exports" checked={exportPhoto} onChange={(on) => setMapView({ exportPhoto: on })} />
        </>
      ) : null}

      {mode === "align" && photo && halfExtents ? (
        <div className={styles.align}>
          <span className={styles.quiet}>Drag the photo; the wheel scales it.</span>
          <label>
            Turn
            <input type="range" min={-180} max={180} step={0.1} value={photo.registration.rotationDeg} onChange={(e) => setRegistration({ rotationDeg: Number(e.target.value) })} />
            {photo.registration.rotationDeg.toFixed(1)}°
          </label>
          <Key size="small" onClick={() => setRegistration(initialRegistration(halfExtents, photo.naturalWidth, photo.naturalHeight))}>
            Fit again
          </Key>
        </div>
      ) : null}
      {mode === "scale" && photo ? (
        <div className={styles.align}>
          {points.length < 2 ? (
            <span className={styles.quiet}>Click two points a known distance apart: {points.length} of 2.</span>
          ) : (
            <NumberField label="Distance between them" unit="mm" value={null} min={0.01} nullable figures={5} onChange={applyScale} />
          )}
        </div>
      ) : null}

      {photo && !halfExtents && !photo.calibrated && mode === null ? <Reason>Set the scale to place spots on it.</Reason> : null}
      {photo === null && stored ? <span className={styles.quiet}>{stored.name} is not loaded; its place is remembered.</span> : null}
      {error ? <Reason>{error}</Reason> : null}
      {photo && notice ? (
        <span className={styles.quiet}>
          {notice}{" "}
          {server === "conflict" ? (
            <Key size="small" disabled={locked} onClick={replaceStoredPhoto}>
              Use this one
            </Key>
          ) : null}
        </span>
      ) : null}
    </div>
  );
}
