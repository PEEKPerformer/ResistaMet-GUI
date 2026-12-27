// The spots of a film, those its mean is made of and those that do not count.

import type { RunEntry } from "../../generated/results";
import { figureWords } from "../../lib/results/words";
import { clock } from "../../lib/resultsToday";
import { Table } from "../../ui";
import styles from "./results.module.css";

export function FilmSpots({ film, onOpen }: { film: RunEntry; onOpen: (id: string) => void }) {
  return (
    <Table
      label={`Spots of ${film.sample}`}
      columns={[
        { id: "spot", head: "Spot", text: true, cell: (run) => run.spot?.label || String(run.spot?.index) },
        { id: "value", head: "Sheet resistance", cell: (run) => figureWords(run.figure).number },
        { id: "u", head: "± u", text: true, cell: (run) => figureWords(run.figure).rest },
        { id: "time", head: "Time", minor: true, cell: (run) => clock(run.started_at) },
        { id: "note", head: "", text: true, cell: (run) => <span className={styles.flagged}>{run.doubts.join(", ")}</span> },
      ]}
      rows={film.spots}
      rowKey={(run) => run.id}
      onSelect={(run) => onOpen(run.id)}
      excluded={(run) => !run.spot?.counted}
    />
  );
}
