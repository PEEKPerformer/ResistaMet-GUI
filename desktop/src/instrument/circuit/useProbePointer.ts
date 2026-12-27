// What the pointer does on the probe's picture: place the probe, turn its array,
// move or scale the photograph, or pick the two points of its scale.

import { useEffect, useRef, type PointerEvent, type RefObject } from "react";
import type { FigurePhoto } from "../../lib/map/figure";
import { toFigure, toSample, type Point, type Registration } from "../../lib/map/geometry";
import { draggedPhoto, scaledPhoto, wheelFactor } from "./photoMoves";
import { draggedAngle, dropPosition, ringRadius, type ProbeLayout } from "./probeLayout";

/** What the pointer does instead of placing the probe. */
export type PhotoTool =
  | { kind: "align"; onMove: (registration: Registration) => void }
  /** Two points a known distance apart; `points` are the ones picked so far, mm. */
  | { kind: "scale"; points: Point[]; onPoint: (at: Point) => void };

interface Options {
  layout: ProbeLayout;
  spacingMm: number;
  position: Point | null;
  photo: FigurePhoto | null;
  photoTool: PhotoTool | null;
  onPosition: ((at: Point | null) => void) | undefined;
  onAngle: ((degrees: number) => void) | undefined;
}

/** Each move is worked out from where the drag began: the pointer can move
 *  twice before the page has drawn the first. */
type Drag = { kind: "probe"; grip: Point } | { kind: "angle" } | { kind: "photo"; from: Point; placed: Registration };

export function useProbePointer(svg: RefObject<SVGSVGElement | null>, { layout, spacingMm, position, photo, photoTool, onPosition, onAngle }: Options) {
  const drag = useRef<Drag | null>(null);
  const { view, pane, width, height } = layout;

  /** The pointer in the drawing's own units, whatever the page is zoomed to. */
  const pointer = (e: { clientX: number; clientY: number }): Point => {
    const box = svg.current!.getBoundingClientRect();
    return { x: ((e.clientX - box.left) / box.width) * width, y: ((e.clientY - box.top) / box.height) * height };
  };
  const hold = (e: PointerEvent<SVGElement>, next: Drag) => {
    drag.current = next;
    svg.current?.setPointerCapture(e.pointerId);
  };

  const onPointerDown = (e: PointerEvent<SVGSVGElement>) => {
    const at = pointer(e);
    const inPane = at.x >= pane.x && at.x <= pane.x + pane.width && at.y >= pane.y && at.y <= pane.y + pane.height;
    if (e.button !== 0 || !inPane) return;
    if (photoTool?.kind === "scale") {
      photoTool.onPoint(toSample(view, at));
    } else if (photoTool?.kind === "align") {
      if (photo) hold(e, { kind: "photo", from: toSample(view, at), placed: photo.registration });
    } else if (onPosition) {
      const centre = position && toFigure(view, position);
      const gripped = centre !== null && Math.hypot(at.x - centre.x, at.y - centre.y) <= ringRadius(layout, spacingMm);
      // Taking hold of the probe does not move it; a click beside it does.
      hold(e, { kind: "probe", grip: gripped ? { x: centre.x - at.x, y: centre.y - at.y } : { x: 0, y: 0 } });
      if (!gripped) onPosition(dropPosition(view, pane, at));
    }
  };

  const onPointerMove = (e: PointerEvent<SVGSVGElement>) => {
    const held = drag.current;
    if (held === null) return;
    const at = pointer(e);
    if (held.kind === "probe") {
      onPosition?.(dropPosition(view, pane, { x: at.x + held.grip.x, y: at.y + held.grip.y }));
    } else if (held.kind === "angle") {
      if (position) onAngle?.(draggedAngle(view, position, at, e.shiftKey));
    } else if (photoTool?.kind === "align") {
      photoTool.onMove(draggedPhoto(held.placed, held.from, toSample(view, at)));
    }
  };

  const release = () => {
    drag.current = null;
  };

  // The wheel scales the photograph about the pointer. React's own wheel
  // handler is passive and cannot keep the page from scrolling.
  // It turns faster than the page draws, so each notch starts from the last.
  const placed = useRef(photo?.registration);
  placed.current = photo?.registration;
  const wheel = useRef<(e: WheelEvent) => void>(() => undefined);
  wheel.current = (e) => {
    if (photoTool?.kind !== "align" || !placed.current) return;
    e.preventDefault();
    placed.current = scaledPhoto(placed.current, toSample(view, pointer(e)), wheelFactor(e.deltaY));
    photoTool.onMove(placed.current);
  };
  const aligning = photoTool?.kind === "align";
  useEffect(() => {
    const element = svg.current;
    if (!aligning || !element) return;
    const onWheel = (e: WheelEvent) => wheel.current(e);
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [svg, aligning]);

  return {
    handlers: { onPointerDown, onPointerMove, onPointerUp: release, onPointerCancel: release },
    /** For the handle at the last tip. */
    startTurn: (e: PointerEvent<SVGElement>) => hold(e, { kind: "angle" }),
  };
}
