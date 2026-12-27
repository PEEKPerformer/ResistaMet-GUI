// What stands in the frame's drawing slots: the plane, from its own gallery's
// cases, and a plain trace where a view has a plot.

import type { Draw } from "../src/frame";
import { Plane, type PlaneProps } from "../src/instrument/plane/Plane";
import { CASES } from "./plane/cases";

export const plane =
  (name: string): Draw =>
  (size) => <Plane {...(CASES[name] as PlaneProps)} {...size} />;

/** The small plane before a run: the box that is asked for, nothing on it. */
export const askedPlane: Draw = (size) => {
  const asked = CASES["running-hazard"];
  if (asked?.face !== "small") return null;
  return <Plane {...asked} {...size} output="off" reported={{ source: false, limit: false }} reading={null} recent={null} />;
};

/** A trace in a quantity's colour. */
export const trace =
  (quantity: "r" | "v" | "i"): Draw =>
  ({ width, height }) => {
    const points = Array.from({ length: 300 }, (_, i) => {
      const wander = Math.sin(i / 23) * 0.16 + Math.sin(i * 1.7) * 0.09 + Math.sin(i * 4.3) * 0.07;
      return `${((i / 299) * width).toFixed(1)} ${(height * (0.5 + wander)).toFixed(1)}`;
    });
    return (
      <svg width={width} height={height} role="img" aria-label="Stand-in for the plot" fill="none">
        {[0.2, 0.4, 0.6, 0.8].map((at) => (
          <path key={at} d={`M0 ${height * at}H${width}`} stroke="var(--glass-line)" />
        ))}
        <path d={`M${points.join("L")}`} stroke={`var(--quantity-${quantity})`} strokeWidth="2" strokeLinejoin="round" />
      </svg>
    );
  };
