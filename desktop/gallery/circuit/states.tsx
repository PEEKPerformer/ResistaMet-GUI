// The states of the circuit. The data are made up; what they stand for is in
// each state's name.

import { useState, type ReactNode } from "react";
import type { Outline, Point, Registration } from "../../src/lib/map/geometry";
import { Probe, type ProbeProps } from "../../src/instrument/circuit/Probe";
import type { ProbeSpot } from "../../src/instrument/circuit/probeSpots";
import type { CircuitReport } from "../../src/instrument/circuit/report";
import { VdpWiring, type VdpWiringProps } from "../../src/instrument/circuit/VdpWiring";
import type { WiringStep } from "../../src/instrument/circuit/vdpMoves";
import { Wiring, type WiringProps } from "../../src/instrument/circuit/Wiring";

interface Box {
  width: number;
  height: number;
}

export interface GalleryState extends Box {
  name: string;
  draw: (box: Box) => ReactNode;
}

const said = (over: Partial<CircuitReport> = {}): CircuitReport => ({ output: "on", wires: 4, terminals: "front", atLimit: false, ...over });
const OFF = said({ output: "off", wires: null });
const LOST = said({ output: "unknown" });

/* --- two-ended -------------------------------------------------------------- */

const wiring = (name: string, props: Partial<WiringProps>, box: Box = { width: 440, height: 290 }): GalleryState => ({
  name,
  ...box,
  draw: (b) => <Wiring {...b} report={said()} asked={4} sample="wafer A3" {...props} />,
});

const WIRING: GalleryState[] = [
  wiring("Ready, 4-wire asked", { report: OFF }),
  wiring("Off, 4-wire reported", { report: said({ output: "off" }) }),
  wiring("Live, 4-wire", { flow: true }),
  wiring("Live, 2-wire: leads in the number", { report: said({ wires: 2 }), asked: 2, flow: true }),
  wiring("Paused, still live", { paused: true }),
  wiring("Live, nothing reported yet", { report: said({ wires: null, terminals: null }) }),
  wiring("Asked 4-wire, reports 2-wire", { report: said({ wires: 2, output: "off" }) }),
  wiring("At the limit", { report: said({ atLimit: true }), limit: "5 V" }),
  wiring("60 V, 2-wire, live", { report: said({ wires: 2 }), asked: 2, hazard: "60 V", quantity: "V", sample: "PVDF-03" }),
  wiring("60 V, 4-wire, live", { hazard: "60 V", quantity: "V", sample: "PVDF-03" }),
  wiring("60 V asked, output off", { report: OFF, asked: 2, hazard: "60 V", quantity: "V", sample: "PVDF-03" }),
  wiring("Lost contact", { report: LOST }),
  wiring("Rear terminals, current the other way", { report: said({ terminals: "rear" }), reverse: true }),
  wiring("Pane at 1024", {}, { width: 232, height: 210 }),
  wiring("Pane at 1024, disagrees", { report: said({ wires: 2 }) }, { width: 232, height: 210 }),
  wiring("Pane at 1440", { report: said({ wires: 2 }), asked: 2 }, { width: 328, height: 250 }),
  wiring("Wide", { sample: "AgNW-C-07" }, { width: 1100, height: 270 }),
];

/* --- four-point --------------------------------------------------------------- */

const DISC: Outline = { shape: "circle", diameterMm: 50 };
const STRIP: Outline = { shape: "rectangle", lengthMm: 30, widthMm: 18 };

const spot = (index: number, x: number, y: number, value: number, over: Partial<ProbeSpot> = {}): ProbeSpot => ({
  index,
  label: `Spot ${index}`,
  at: { x, y },
  angleDeg: null,
  value,
  excluded: false,
  edgeNote: null,
  ...over,
});

const SPOTS = [
  spot(1, 0, 0, 47.2),
  spot(2, 10, 0, 47.0),
  spot(3, 0, 10, 46.7),
  spot(4, -10, 0, 47.6),
  spot(5, 0, -10, 47.9),
  spot(6, -14.1, 14.1, 58.9, { excluded: true }),
  spot(7, 14.1, 14.1, 46.3),
  spot(8, 14.1, -14.1, 47.5),
  spot(9, -14.1, -14.1, 48.4, { edgeNote: "+2.4 %" }),
];

/** A photograph of a sample, near enough: a rough film on a slide. */
const PHOTO_SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900"><rect width="1200" height="900" fill="#9a9184"/><rect x="90" y="110" width="1020" height="700" rx="16" fill="#d9dcd6"/><path d="M180 200Q600 150 1030 215L1010 700Q620 760 190 690z" fill="#5b6672"/><path d="M300 300Q560 260 780 420T1000 600" stroke="#46505b" stroke-width="26" fill="none"/></svg>`;
const PHOTO = {
  href: `data:image/svg+xml,${encodeURIComponent(PHOTO_SVG)}`,
  naturalWidth: 1200,
  naturalHeight: 900,
  registration: { mmPerPx: 0.036, centreXmm: 0.3, centreYmm: 0.2, rotationDeg: 4 },
  calibrated: true,
};

const FACE: Pick<ProbeProps, "spacingMm" | "angleDeg" | "outline" | "position" | "report" | "spots"> = {
  spacingMm: 1.016,
  angleDeg: 0,
  outline: DISC,
  position: { x: -18.7, y: 6.8 },
  report: said({ output: "off" }),
  spots: SPOTS,
};
const still = () => undefined;

const probe = (name: string, props: Partial<ProbeProps>, box: Box = { width: 720, height: 470 }): GalleryState => ({
  name,
  ...box,
  draw: (b) => <Probe {...b} {...FACE} {...props} />,
});

const PROBE: GalleryState[] = [
  probe("Next spot near the edge", { onPosition: still, onAngle: still, onSelect: still, edge: { state: "caution", relativeError: 0.024 } }),
  probe("Measuring", { report: said(), edge: { state: "caution", relativeError: 0.024 } }),
  probe("A tip off the sample", { position: { x: 24, y: 2 }, onPosition: still, edge: { state: "off", relativeError: null } }),
  probe("Rectangle, array at 60 degrees, measuring", {
    outline: STRIP,
    position: { x: 9, y: -4 },
    angleDeg: 60,
    report: said(),
    spots: [spot(1, 0, 0, 212, { angleDeg: 60 }), spot(2, -9, 4, 219, { angleDeg: 60 })],
    selected: 2,
    onSelect: still,
    labels: "value",
  }),
  probe("Photograph under the outline", { outline: STRIP, photo: PHOTO, position: { x: 6, y: 3 }, spots: [spot(1, 0, 0, 212), spot(2, -9, 4, 219), spot(3, 3, -5, 224)], onPosition: still }),
  probe("Cells, first run of the day has no position", { cells: true, position: null, spots: SPOTS }),
  probe("No edges entered", { outline: { shape: "unbounded" }, position: null, spots: [], report: said() }),
  probe("Sample size missing", { outline: null, position: null, spots: [] }),
  probe("60 V on the tips", { report: said(), hazard: "60 V" }),
  probe("Lost contact", { report: LOST, hazard: "60 V" }),
  probe("Paused at the limit", { report: said({ atLimit: true }), limit: "5 V", paused: true, edge: { state: "ok", relativeError: 0.003 } }),
  probe("Reports 2-wire", { report: said({ wires: 2 }), edge: { state: "ok", relativeError: 0.003 } }),
  probe("Tall", { report: said(), edge: { state: "ok", relativeError: 0.003 } }, { width: 420, height: 660 }),
  probe("Pane at 1024", { onPosition: still }, { width: 300, height: 330 }),
  probe("Pane at 1024, near the edge", { report: said({ atLimit: true }), limit: "5 V", edge: { state: "caution", relativeError: 0.024 } }, { width: 300, height: 330 }),
  probe("Pane at 1024, tall", { report: said() }, { width: 240, height: 500 }),
  probe("Large", { report: said(), edge: { state: "caution", relativeError: 0.024 } }, { width: 1080, height: 620 }),
];

/* --- van der Pauw ---------------------------------------------------------------- */

const step = (index: number, force_hi: string, force_lo: string, sense_hi: string, sense_lo: string): WiringStep => ({ index, name: `Geometry ${index + 1} of 4`, force_hi, force_lo, sense_hi, sense_lo });
/** As GET /schema/settings lists them. */
const STEPS = [step(0, "C2", "C1", "C3", "C4"), step(1, "C3", "C2", "C4", "C1"), step(2, "C4", "C3", "C1", "C2"), step(3, "C1", "C4", "C2", "C3")];
const CABLES: NonNullable<VdpWiringProps["cables"]> = {
  forceHi: { colour: "#c8202c", name: "red" },
  forceLo: { colour: "#f2c200", name: "yellow" },
  senseHi: { colour: "#1b1b1b", name: "black" },
  senseLo: { colour: "#2f7fd0", name: "blue" },
};
const TWO = ["12.412 Ω", "12.583 Ω", null, null];

const vdp = (name: string, props: Partial<VdpWiringProps>, box: Box = { width: 820, height: 610 }): GalleryState => ({
  name,
  ...box,
  draw: (b) => (
    <VdpWiring {...b} report={said({ output: "off" })} steps={STEPS} current={2} connected={1} resistances={TWO} sample="ITO-04" cables={CABLES} onRetake={still} {...props} />
  ),
});

const VDP: GalleryState[] = [
  vdp("First connection", { current: 0, connected: null, resistances: [null, null, null, null], report: OFF }),
  vdp("Move to wiring 3", {}),
  vdp("Measuring wiring 3", { report: said(), connected: 2 }),
  vdp("Retake of wiring 1 from 3: opposite corners", { current: 0, connected: 2, resistances: ["12.412 Ω", "12.583 Ω", "12.391 Ω", null] }),
  vdp("Retake of wiring 2 from 3: back", { current: 1, connected: 2, resistances: ["12.412 Ω", "12.583 Ω", "12.391 Ω", null] }),
  vdp("Before a run", { current: 0, connected: null, resistances: [null, null, null, null], words: { step: "First wiring", note: "1 mA each way, up to 5 V.", preview: true } }),
  vdp("A reading to check", { current: 1, connected: 1, resistances: ["12.412 Ω", "−12.583 Ω", null, null], doubtful: [1], words: { step: "Check wiring 2 and measure it again", note: "The resistance is negative. Two leads are swapped, or the signal is lost in the noise.", alarm: true } }),
  vdp("60 V on the leads", { report: said(), connected: 2, hazard: "60 V" }),
  vdp("Lost contact", { report: LOST, connected: 2 }),
  vdp("Reports 2-wire", { report: said({ wires: 2 }), connected: 2 }),
  vdp("No cable colours, 1024", { cables: {} }, { width: 590, height: 420 }),
  vdp("Narrow and tall", {}, { width: 400, height: 640 }),
  vdp("Pane at 1024", {}, { width: 256, height: 430 }),
  vdp("Large", { report: said(), connected: 2 }, { width: 1180, height: 860 }),
];

export const SHEETS: Record<string, GalleryState[]> = { wiring: WIRING, probe: PROBE, vdp: VDP };

/* --- to play with ------------------------------------------------------------------ */

function PlayProbe() {
  const [at, setAt] = useState<Point | null>(null);
  const [angle, setAngle] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  return (
    <>
      <Probe width={720} height={470} {...FACE} position={at} angleDeg={angle} selected={selected} onPosition={setAt} onAngle={setAngle} onSelect={setSelected} />
      <output>{JSON.stringify({ at, angle, selected })}</output>
    </>
  );
}

function PlayPhoto() {
  const [registration, setRegistration] = useState<Registration>(PHOTO.registration);
  const [points, setPoints] = useState<Point[]>([]);
  const scaling = new URLSearchParams(location.search).has("scale");
  return (
    <>
      <Probe
        width={720}
        height={470}
        {...FACE}
        outline={scaling ? { shape: "unbounded" } : STRIP}
        spots={[]}
        position={null}
        photo={{ ...PHOTO, registration }}
        photoTool={scaling ? { kind: "scale", points, onPoint: (p) => setPoints((before) => [...before, p]) } : { kind: "align", onMove: setRegistration }}
        onPosition={() => {
          throw new Error("the probe must stay where it is while the photograph is handled");
        }}
      />
      <output>{JSON.stringify({ registration, points })}</output>
    </>
  );
}

function PlayVdp() {
  const [retaken, setRetaken] = useState<number[]>([]);
  return (
    <>
      <VdpWiring width={820} height={610} report={said({ output: "off" })} steps={STEPS} current={2} connected={1} resistances={TWO} sample="ITO-04" cables={CABLES} onRetake={(i) => setRetaken([...retaken, i])} />
      <output>{JSON.stringify({ retaken })}</output>
    </>
  );
}

export const PLAY: Record<string, () => ReactNode> = { probe: PlayProbe, photo: PlayPhoto, vdp: PlayVdp };
