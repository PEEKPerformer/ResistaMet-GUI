// Each mode's icon is its own movement on the plane: what is held, and which
// way the point goes when the sample changes. The colour is the quantity that
// is measured. A closed box round it marks a test, with its settings fixed.

import type { ReactNode } from "react";
import type { Mode } from "../../generated/settings.ts";
import styles from "./plane.module.css";

export type Movement = Mode | "iv" | "over_time" | "piezoresistive" | "standard" | Page;

/** Entries that measure nothing: no plane, no quantity. */
type Page = "results" | "settings" | "log" | "tests";
const PAGES: ReadonlySet<string> = new Set<Page>(["results", "settings", "log", "tests"]);

const line = (d: string, quantity: string | undefined, dash?: string): ReactNode => (
  <path className={quantity} d={d} strokeDasharray={dash} />
);
const live = (x: number, y: number, fill: string | undefined): ReactNode => (
  <circle className={fill} cx={x} cy={y} r="2.5" stroke="none" />
);

const MOVEMENTS: Record<Movement, ReactNode> = {
  /* Out along one load line. */
  resistance: (
    <>
      {line("M13 10L20 4", styles.r)}
      {live(20, 4, styles.fillR)}
    </>
  ),
  /* Volts held, current free. */
  source_v: (
    <>
      {line("M20 3V17", styles.i, "1 3.4")}
      {live(20, 6, styles.fillI)}
    </>
  ),
  /* Current held, volts free. */
  source_i: (
    <>
      {line("M4 4H22", styles.v, "1 3.4")}
      {live(17, 4, styles.fillV)}
    </>
  ),
  /* Both polarities of one line. */
  four_point: (
    <>
      {line("M7 15L19 5", styles.r)}
      {live(19, 5, styles.fillR)}
      {live(7, 15, styles.fillR)}
    </>
  ),
  /* Two directions through the sample, each both ways. */
  vdp: (
    <>
      {line("M6 13L20 7M9 17L17 3", styles.r)}
      {live(20, 7, styles.fillR)}
      {live(17, 3, styles.fillR)}
    </>
  ),
  /* From end to end: straight, or as the sample bends it. */
  sweep: line("M4 17L22 3", styles.r),
  iv: line("M4 16C10 15.5 11 12 13 10S16 4 22 3.5", styles.r),
  /* One point, wandering. */
  over_time: (
    <>
      {line("M20 9.2A8 7 0 0 0 16.5 3.6", styles.r, "1 3.2")}
      {line("M13 10L19.5 7.6", styles.r)}
      {live(20, 7.4, styles.fillR)}
    </>
  ),
  /* The line fans out with strain. */
  piezoresistive: line("M13 10L21 7M13 10L19.5 4M13 10L16.5 2.6", styles.r),
  /* One line, met exactly. */
  standard: (
    <>
      {line("M13 10L17 6.7", styles.r)}
      <circle className={styles.r} cx="19.4" cy="4.7" r="3" strokeWidth="1.6" />
    </>
  ),
  results: (
    <>
      {line("M3 4H23M3 10H23M3 16H23", styles.rows)}
      {live(7, 4, styles.fillR)}
      {live(16, 10, styles.fillR)}
      {live(11, 16, styles.fillR)}
    </>
  ),
  /* The limit box, held by its corner. */
  settings: (
    <>
      {line("M3 17V4H19", styles.rows, "2.4 3")}
      {line("M3 17H21V6", styles.rows)}
      <rect className={styles.handle} x="18" y="1" width="6" height="6" stroke="none" />
    </>
  ),
  /* Boxes, as round each test. */
  tests: line("M3 3H11V9H3ZM15 3H23V9H15ZM3 12H11V18H3ZM15 12H23V18H15Z", styles.rows),
  log: line("M3 4H20M3 10H13M3 16H23", styles.rows),
};

/** Decorative: the control it sits in carries the name. */
export function ModeIcon({ name, test = false, size = 26 }: { name: Movement; test?: boolean; size?: number }) {
  return (
    <svg className={styles.icon} viewBox="0 0 26 20" width={size} height={(size * 20) / 26} aria-hidden="true">
      {!PAGES.has(name) && <path className={styles.iconAxis} d="M2 10H24M13 1V19" />}
      {test && !PAGES.has(name) && <rect className={styles.iconTest} x="1" y="1" width="24" height="18" rx="1.5" />}
      {MOVEMENTS[name]}
    </svg>
  );
}
