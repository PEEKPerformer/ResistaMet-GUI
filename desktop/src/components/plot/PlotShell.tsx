// What every plot on screen has around it: the picture at the size of its
// container, a cursor with the reading under it, drag to zoom, and the
// buttons that save it. What is drawn, and what the cursor reads, is the
// caller's (lib/plot); this knows pixels and pointers only.

import { useEffect, useId, useMemo, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { SceneSvg } from "./SceneSvg";
import { download, sceneToPng } from "../../lib/map/exportFigure";
import { sceneToSvg } from "../../lib/map/scene";
import { plotFileStem, plotHeading, type PlotAbout } from "../../lib/plot/about";
import { unproject, type Range } from "../../lib/plot/axis";
import { PRINT, SCREEN, type Frame, type PlotFigure } from "../../lib/plot/figure";
import styles from "./Plot.module.css";

export interface CursorReading {
  text: string;
  /** A vertical line through every strip. */
  line?: number;
  dots: { x: number; y: number }[];
}

export interface View {
  x: Range;
  y: Range;
}

interface Props {
  /** Lay the plot out in a frame. A new function means there is something
   *  new to draw; the same one is not called again for a moving pointer. */
  draw: (frame: Frame) => PlotFigure;
  read: (figure: PlotFigure, x: number, y: number) => CursorReading | null;
  /** What a drag selects: a stretch of x, or a box. Without it the plot
   *  shows all there is and does not zoom. */
  zoom?: {
    axes: "x" | "xy";
    onView: (view: View) => void;
    /** Set while a zoom is holding the view: the way back, by name. */
    release: { label: string; run: () => void } | null;
  };
  about: PlotAbout;
  /** The picture in words; its title unless given. */
  description?: string | undefined;
  tools?: ReactNode;
  /** The view's own controls, at the two ends of the line over the plot. The
   *  cursor's reading then stands on the plot, where there is room for it. */
  lead?: ReactNode;
  trail?: ReactNode;
}

/** The size of a saved plot; the PNG has this many pixels to a unit. */
const FILE = { width: 900, height: 560, pixelScale: 3 };

/** A drag shorter than this is a click. */
const DRAG_MIN = 5;

interface Drag {
  figure: PlotFigure;
  fromX: number;
  fromY: number;
  pan: boolean;
}

export function PlotShell({ draw, read, zoom, about, description, tools, lead, trail }: Props) {
  const id = useId().replace(/\W/g, "");
  const chart = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0, text: 11 });
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    const element = chart.current!;
    // The type scale goes by the window's size, and so does the box.
    const measure = () => {
      const now = { width: element.clientWidth, height: element.clientHeight, text: parseFloat(getComputedStyle(element).fontSize) };
      // Drawn again only for a box that has changed.
      setSize((was) => (was.width === now.width && was.height === now.height && was.text === now.text ? was : now));
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    measure();
    return () => observer.disconnect();
  }, []);

  const latest = useMemo(
    () => (size.width > 0 && size.height > 0 ? draw({ id, ...size, palette: SCREEN }) : null),
    [draw, id, size],
  );
  // A live plot stands still under a zoom box, or what is let go of would
  // not be what was drawn round.
  const figure = drag && !drag.pan ? drag.figure : latest;
  const picture = useMemo(() => (figure ? <SceneSvg scene={figure.scene} style={{ width: "100%", height: "100%" }} /> : null), [figure]);
  const reading = figure && pointer && !drag ? read(figure, pointer.x, pointer.y) : null;

  const at = (e: PointerEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    return { x: e.clientX - box.left, y: e.clientY - box.top };
  };

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0 || !figure || !zoom) return;
    const { x, y } = at(e);
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag({ figure, fromX: x, fromY: y, pan: e.shiftKey });
  };
  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const to = at(e);
    setPointer(to);
    // A pan moves the view it started from, so data arriving meanwhile
    // cannot pull the plot out from under the pointer.
    if (drag?.pan) zoom?.onView(selection(drag, drag.fromX - to.x, drag.fromY - to.y));
  };
  const onPointerUp = (e: PointerEvent<SVGSVGElement>) => {
    if (!drag || !zoom) return;
    const { x, y } = at(e);
    setDrag(null);
    if (drag.pan) return;
    const wide = Math.abs(x - drag.fromX) >= DRAG_MIN;
    const tall = zoom.axes === "x" || Math.abs(y - drag.fromY) >= DRAG_MIN;
    if (wide && tall) zoom.onView(box(drag, x, y));
  };

  const save = async (kind: "png" | "svg") => {
    setSaveError(null);
    try {
      const { scene } = draw({ id: "plot", width: FILE.width, height: FILE.height, palette: PRINT, heading: plotHeading(about) });
      const blob = kind === "svg" ? new Blob([sceneToSvg(scene)], { type: "image/svg+xml" }) : await sceneToPng(scene, FILE.pixelScale);
      download(blob, `${plotFileStem(about)}.${kind}`);
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : String(e));
    }
  };

  const said = saveError ? `Not saved: ${saveError}` : (reading?.text ?? "");
  return (
    <div className={styles.host}>
      <div className={styles.bar}>
        {lead}
        <span className={styles.reading}>{lead ? null : said}</span>
        {zoom?.release ? (
          <button type="button" className={styles.release} onClick={zoom.release.run}>
            {zoom.release.label}
          </button>
        ) : null}
        {tools}
        <span className={styles.group}>
          <button type="button" className={styles.tool} onClick={() => void save("png")} title="Save the plot as a PNG in the downloads folder">
            PNG
          </button>
          <button type="button" className={styles.tool} onClick={() => void save("svg")} title="Save the plot as an SVG in the downloads folder">
            SVG
          </button>
        </span>
        {trail}
      </div>
      <div className={styles.chart} ref={chart}>
        {picture}
        <svg
          className={styles.overlay}
          data-zooms={zoom !== undefined}
          role="img"
          aria-label={description ? `${plotHeading(about).title}. ${description}` : plotHeading(about).title}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={() => setDrag(null)}
          onPointerLeave={() => setPointer(null)}
          onDoubleClick={() => zoom?.release?.run()}
        >
          {figure && zoom && drag && !drag.pan && pointer ? <Selection figure={figure} drag={drag} to={pointer} axes={zoom.axes} /> : null}
          {figure && reading?.line !== undefined ? (
            <line className={styles.crosshair} x1={reading.line} x2={reading.line} y1={figure.panels[0]!.top} y2={figure.panels.at(-1)!.bottom} />
          ) : null}
          {reading?.dots.map((dot, i) => <circle key={i} className={styles.dot} cx={dot.x} cy={dot.y} r={4} />)}
        </svg>
        {lead && said ? <p className={styles.said}>{said}</p> : null}
      </div>
    </div>
  );
}

function panelAt(figure: PlotFigure, y: number) {
  return figure.panels.find((panel) => y <= panel.bottom) ?? figure.panels.at(-1)!;
}

function ordered(a: number, b: number): Range {
  return { min: Math.min(a, b), max: Math.max(a, b) };
}

/** The view a zoom box asks for, in data units. */
function box({ figure, fromX, fromY }: Drag, x: number, y: number): View {
  const across = (px: number) => unproject(Math.min(figure.x.to, Math.max(figure.x.from, px)), figure.x.scale, figure.x.from, figure.x.to);
  const panel = panelAt(figure, fromY);
  const up = (py: number) => unproject(Math.min(panel.bottom, Math.max(panel.top, py)), panel.scale, panel.bottom, panel.top);
  return { x: ordered(across(fromX), across(x)), y: ordered(up(fromY), up(y)) };
}

/** The view the drag began in, moved by (dx, dy) pixels. */
function selection({ figure, fromY }: Drag, dx: number, dy: number): View {
  const { scale, from, to } = figure.x;
  const panel = panelAt(figure, fromY);
  const up = (py: number) => unproject(py + dy, panel.scale, panel.bottom, panel.top);
  return {
    x: { min: unproject(from + dx, scale, from, to), max: unproject(to + dx, scale, from, to) },
    y: ordered(up(panel.bottom), up(panel.top)),
  };
}

function Selection({ figure, drag, to, axes }: { figure: PlotFigure; drag: Drag; to: { x: number; y: number }; axes: "x" | "xy" }) {
  const clampX = (x: number) => Math.min(figure.x.to, Math.max(figure.x.from, x));
  const x = ordered(clampX(drag.fromX), clampX(to.x));
  const y = axes === "xy" ? ordered(drag.fromY, to.y) : { min: figure.panels[0]!.top, max: figure.panels.at(-1)!.bottom };
  return <rect className={styles.selection} x={x.min} y={y.min} width={x.max - x.min} height={y.max - y.min} />;
}

/** A button that stays down. */
export function PlotToggle({ on, onChange, disabled, title, children }: { on: boolean; onChange: (on: boolean) => void; disabled?: boolean; title?: string; children: ReactNode }) {
  return (
    <button type="button" className={styles.tool} aria-pressed={on} disabled={disabled} title={title} onClick={() => onChange(!on)}>
      {children}
    </button>
  );
}
