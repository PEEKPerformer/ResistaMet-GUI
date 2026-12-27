// The spots of a film: where they are on it, when their runs say so, and each
// one's value. Those that do not count in the mean are struck out.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { Drawing } from "../../frame";
import type { SpotMap } from "../../generated/maps";
import type { RunDetail, RunEntry } from "../../generated/results";
import { FilmMap } from "../../instrument/circuit/FilmMap";
import { probeSpots } from "../../instrument/circuit/probeSpots";
import { reasonText } from "../../lib/apiError";
import { outlineOf, spacingOf } from "../../lib/results/film";
import { figureWords } from "../../lib/results/words";
import { clock } from "../../lib/resultsToday";
import { Table } from "../../ui";
import styles from "./results.module.css";

const EDGE_WARN_PCT = 1;

export function FilmSpots({ film, onOpen }: { film: RunEntry; onOpen: (id: string) => void }) {
  const { map, newest, problem } = useMap(film);
  const placed = map?.spots?.some((spot) => typeof spot.x_mm === "number") ?? false;
  const open = (index: number | null) => {
    const spot = film.spots.find((one) => one.spot?.index === index && one.spot.counted);
    if (spot) onOpen(spot.id);
  };
  return (
    <>
      {map && placed ? (
        <div className={styles.film}>
          <Drawing
            draw={(size) => (
              <FilmMap {...size} outline={outlineOf(newest?.summary)} spacingMm={spacingOf(newest?.summary)} spots={probeSpots(map.spots ?? [], "rs", EDGE_WARN_PCT, new Set())} onSelect={open} />
            )}
          />
        </div>
      ) : null}
      {problem ? <p className={styles.flagged}>No picture of the film: {problem}</p> : null}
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
    </>
  );
}

/** Where the spots are is in the map's own record, the size of the sample in
 *  the header of the last spot measured. */
function useMap(film: RunEntry): { map: SpotMap | null; newest: RunDetail | null; problem: string | null } {
  const api = useApi();
  const [found, setFound] = useState<{ of: RunEntry; map: SpotMap | null; newest: RunDetail | null; problem: string | null } | null>(null);
  useEffect(() => {
    let current = true;
    const last = film.spots.reduce((a, b) => (b.started_at > a.started_at ? b : a));
    Promise.all([api.map(film.spots[0]!.spot!.map_id, film.operator ?? film.folder), api.run(last.id)]).then(
      ([map, newest]) => current && setFound({ of: film, map, newest, problem: null }),
      (reason: unknown) => current && setFound({ of: film, map: null, newest: null, problem: reasonText(reason) }),
    );
    return () => {
      current = false;
    };
  }, [api, film]);
  return found?.of.id === film.id ? found : { map: null, newest: null, problem: null };
}
