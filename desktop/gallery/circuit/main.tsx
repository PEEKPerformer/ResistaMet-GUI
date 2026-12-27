// Every state of the circuit's drawings, from fixed data and without a backend:
// npm run dev, then
//
//   /gallery/circuit/?sheet=wiring     a page of states; also probe, vdp
//   /gallery/circuit/?play=probe       one that answers the pointer; also photo, vdp
//   &theme=light                       in the light theme

import { createRoot } from "react-dom/client";
import "../../src/styles/theme.css";
import { PLAY, SHEETS } from "./states";
import styles from "./gallery.module.css";

const query = new URLSearchParams(location.search);
document.documentElement.dataset.theme = query.get("theme") ?? "dark";
document.body.className = styles.page!;

const Play = PLAY[query.get("play") ?? ""];
const states = SHEETS[query.get("sheet") ?? "wiring"] ?? [];

createRoot(document.getElementById("root")!).render(
  Play ? (
    <Play />
  ) : (
    <main className={styles.sheet}>
      {states.map(({ name, width, height, draw }) => (
        <figure key={name} className={styles.state}>
          <figcaption>
            {name} <span>{`${width} x ${height}`}</span>
          </figcaption>
          <div className={styles.box} style={{ width, height }}>
            {draw({ width, height })}
          </div>
        </figure>
      ))}
    </main>
  ),
);
