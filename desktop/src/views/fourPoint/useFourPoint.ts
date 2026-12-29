// What the four-point view knows, put together once: the film and its map, the
// one size, where the next spot goes, what the backend makes of it, and Start.

import { useCallback, useMemo, useRef } from "react";
import { useApi } from "../../app/AppContext";
import type { MapSpot, SpotMap } from "../../generated/maps";
import { offWords } from "../../instrument/circuit/probeSpots";
import { tipsOffSample } from "../../instrument/circuit/probeLayout";
import { FOUR_POINT_FIELDS } from "../../lib/fields";
import { outlineFromSettings, type Outline, type Point } from "../../lib/map/geometry";
import type { MapOwner } from "../../lib/map/mapId";
import { nextPoint, patternPoints, type NextPoint } from "../../lib/map/pattern";
import { probeFits } from "../../lib/map/correctionWords";
import { SIZE_KEYS, isComplete, settingsFor, sizeOf, twoSizes, type SampleSize, type TwoSizes } from "../../lib/map/sampleSize";
import type { Blocker } from "../../lib/startBlockers";
import { goToField } from "../../ui";
import { useMapView } from "../../state/mapView";
import { selectedSourceCurrent, useSession } from "../../state/session";
import { mapUnread, prepareSpot } from "../../state/spotMap";
import { activeMap, activeMapId, nextIndex, useSpots, type SpotsState } from "../../state/spots";
import { useUi } from "../../state/ui";
import { useRun, type Run } from "../shared/useRun";
import { useMapSync } from "./useMapSync";
import { useSpotCheck, type SpotCheck } from "./useSpotCheck";

/** How the backend's words about a size begin (lib/issueText.ts). */
const ABOUT_THE_SIZE = FOUR_POINT_FIELDS.flatMap(({ fields }) => fields.filter(({ key }) => SIZE_KEYS.includes(key)).map(({ label }) => `${label}:`));

export interface FourPoint {
  run: Run;
  /** Null until there is an operator. */
  owner: MapOwner | null;
  mapId: string | null;
  map: SpotMap | null;
  spots: readonly MapSpot[];
  state: SpotsState;
  /** The run's own settings while one is going, else what is on the strip. */
  measurement: Readonly<Record<string, unknown>>;
  size: SampleSize;
  onSize: (size: SampleSize) => void;
  /** The profile has two; Start waits for one to be chosen. */
  sizes: TwoSizes | null;
  outline: Outline | null;
  spacingMm: number;
  angleDeg: number;
  edgeWarnPct: number;
  /** Where the spot being measured is, or the next one goes. */
  at: Point | null;
  /** The pattern's word on that, when it is the pattern's place. */
  suggested: NextPoint | null;
  /** A pattern is chosen and has a spot at every place. */
  patternDone: boolean;
  check: SpotCheck;
  /** The number of the spot being measured, or of the next one. */
  index: number;
  /** The current the finder chose for the run that is going. */
  foundCurrent: number | null;
  blockers: Blocker[];
  start: () => void;
}

const NONE: readonly MapSpot[] = [];

function numberOf(settings: Readonly<Record<string, unknown>>, key: string, fallback: number): number {
  const value = settings[key];
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

/** The same object for as long as it says the same: `at` and the outline are
 *  worked out anew on every render, and what follows from them is not cheap. */
function useSame<T>(value: T): T {
  const kept = useRef(value);
  if (JSON.stringify(kept.current) !== JSON.stringify(value)) kept.current = value;
  return kept.current;
}

export function useFourPoint(): FourPoint {
  const api = useApi();
  const session = useSession();
  const { username, sampleName } = useUi();
  const run = useRun("four_point");
  const state = useSpots();
  const { pattern } = useMapView();

  // A map is the runs of one operator on one sample name.
  const owner = useMemo(() => (username === null ? null : { user: username, sample: sampleName }), [username, sampleName]);
  const readMap = useMapSync(api, owner);
  const mapId = activeMapId(state, owner);
  const map = activeMap(state, owner);
  const spots = map?.spots ?? NONE;

  const { overrides, resolved, onChange } = run;
  const measurement = useMemo(
    () => (run.running ? (run.panel.values ?? {}) : { ...resolved?.settings.measurement, ...overrides }),
    [run.running, run.panel.values, resolved, overrides],
  );
  const outline = useSame(outlineFromSettings(measurement));
  const spacingMm = numberOf(measurement, "fpp_spacing_cm", 0.1016) * 10;
  const angleDeg = numberOf(measurement, "fpp_array_angle_deg", 0);

  const points = useMemo(() => patternPoints(pattern, outline, angleDeg, spacingMm), [pattern, outline, angleDeg, spacingMm]);
  const measuredAt = useMemo(() => spots.flatMap(({ x_mm: x, y_mm: y }) => (typeof x === "number" && typeof y === "number" ? [{ x, y }] : [])), [spots]);
  const suggested = state.pending === null && state.redo === null ? nextPoint(points, measuredAt) : null;
  const { pending, running } = state;
  const placed = run.running
    ? typeof running?.x_mm === "number" && typeof running.y_mm === "number"
      ? { x: running.x_mm, y: running.y_mm }
      : null
    : pending === null
      ? (suggested?.at ?? null)
      : { x: pending.x_mm, y: pending.y_mm };
  const at = useSame(placed);
  // A run somebody else started has its own settings, not the strip's.
  const asked = useMemo(
    () => (run.running ? Object.fromEntries(Object.keys(overrides).map((key) => [key, measurement[key] ?? overrides[key]])) : overrides),
    [run.running, measurement, overrides],
  );
  const check = useSpotCheck(username, asked, at);

  const onSize = useCallback(
    (size: SampleSize) => {
      for (const [key, value] of Object.entries(settingsFor(size))) onChange(key, value);
    },
    [onChange],
  );
  const size = useSame(sizeOf(measurement));
  const sizes = run.running ? null : twoSizes(measurement);

  const own: Blocker[] = [];
  if (sizes !== null) own.push({ text: "Choose the film’s size." });
  else if (!isComplete(size)) own.push({ text: "Enter the film’s size." });
  else if (check.current && check.answer !== null && !probeFits(check.answer)) own.push({ text: "The probe does not fit on this film. \u201cNo size\u201d takes it as an infinite sheet.", retry: () => goToField("Film") });
  const tipsOff = at === null ? [] : tipsOffSample(outline, at, angleDeg, spacingMm);
  if (tipsOff.length > 0) own.push({ text: `${offWords(tipsOff)}.` });
  if (state.mapError !== null && mapId !== null) own.push({ text: mapUnread(state.mapError), retry: readMap });
  // A size half entered is on the backend's list as well, in its own words.
  const blockers = run.blockers(own).filter(({ text }) => isComplete(size) || !ABOUT_THE_SIZE.some((name) => text.startsWith(name)));
  if (run.commands.waiting("start")) blockers.push({ text: "Starting.", passing: true });

  return {
    run,
    owner,
    mapId,
    map,
    spots,
    state,
    measurement,
    size,
    onSize,
    sizes,
    outline,
    spacingMm,
    angleDeg,
    edgeWarnPct: numberOf(measurement, "fpp_edge_warn_pct", 1),
    at,
    suggested,
    patternDone: points.length > 0 && nextPoint(points, measuredAt) === null,
    check,
    index: run.running && running !== null ? running.index : nextIndex(state, map),
    foundCurrent: selectedSourceCurrent(session, "four_point"),
    blockers,
    start: () => {
      if (owner !== null) void run.start(async () => ({ spot: await prepareSpot(api, owner, at && { x_mm: at.x, y_mm: at.y }) }));
    },
  };
}
