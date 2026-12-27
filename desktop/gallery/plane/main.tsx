// Every face and case of the V-I plane, from fixed data and without a backend:
// npm run dev, then
//
//   /gallery/plane/                 all of them
//   /gallery/plane/?theme=light     in the light theme
//   /gallery/plane/?case=live       the small face and the lamp, fed at 10 Hz

import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ModeIcon, Plane, type Movement } from "../../src/instrument/plane/Plane.tsx";
import "../../src/styles/theme.css";
import { CASES, readings } from "./cases.ts";
import styles from "./gallery.module.css";

const MODES: Movement[] = [
  "resistance",
  "source_v",
  "source_i",
  "four_point",
  "sweep",
  "iv",
  "vdp",
  "over_time",
  "piezoresistive",
  "standard",
  "results",
];
const query = new URLSearchParams(location.search);
document.documentElement.dataset.theme = query.get("theme") ?? "dark";

const surface = (name: string): string | undefined =>
  !name.startsWith("lamp")
    ? styles.glass
    : name.includes("hazard")
      ? styles.hazard
      : name.includes("off") || name.includes("unknown")
        ? styles.panel
        : styles.lit;

function Case({ name }: { name: string }) {
  return (
    <figure id={name}>
      <figcaption>{name}</figcaption>
      <div className={surface(name)}>
        <Plane {...CASES[name]!} />
      </div>
    </figure>
  );
}

/** What a view does during a run: a new reading ten times a second. */
function Live() {
  const [count, setCount] = useState(200);
  const [all] = useState(() => readings(4000, 0.10248, 60e-6, 1e-3, 0.12e-6));
  useEffect(() => {
    const timer = setInterval(() => setCount((n) => n + 1), 100);
    return () => clearInterval(timer);
  }, []);
  const running = CASES["running"]!;
  const lit = CASES["lamp-on"]!;
  if (running.face !== "small" || lit.face !== "lamp") return null;
  const [v, i] = [all.v[count]!, all.i[count]!];
  const recent = { v: all.v.slice(0, count + 1), i: all.i.slice(0, count + 1) };
  return (
    <div className={styles.glass} data-count={count}>
      <Plane {...running} recent={recent} reading={{ ...running.reading!, v, i, ohms: v / i }} />
      <div className={styles.lit}>
        <Plane {...lit} reading={{ v, i, atLimit: false }} />
      </div>
    </div>
  );
}

function Gallery() {
  if (query.get("case") === "live") return <Live />;
  return (
    <main className={styles.gallery}>
      <figure id="icons">
        <figcaption>icons</figcaption>
        <div className={styles.panel}>
          {MODES.map((name) => (
            <span key={name}>
              <ModeIcon name={name} /> {name}
            </span>
          ))}
          <span>
            <ModeIcon name="four_point" test /> four_point, as a test
          </span>
        </div>
      </figure>
      {Object.keys(CASES).map((name) => (
        <Case key={name} name={name} />
      ))}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Gallery />
  </StrictMode>,
);
