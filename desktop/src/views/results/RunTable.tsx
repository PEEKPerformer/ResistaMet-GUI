// The record as a list. One row is open, and is the one Tab reaches: the
// arrow keys go through the runs, right and left open and close a film's
// spots, Space ticks a run to be compared.

import { useEffect, useMemo, useRef, type KeyboardEvent } from "react";
import { ModeIcon, type Movement } from "../../instrument/plane/ModeIcon";
import type { RunEntry } from "../../generated/results";
import { sentence } from "../../lib/format";
import { listRows, step, type ListRow } from "../../lib/results/rows";
import { endingOf, figureWords, measuredWith } from "../../lib/results/words";
import { Shortened } from "../../ui";
import styles from "./results.module.css";

export interface RunTableProps {
  runs: readonly RunEntry[];
  bySample: boolean;
  /** Whose runs they are is worth a column. */
  operators: boolean;
  opened: string | null;
  onOpen: (id: string) => void;
  ticked: ReadonlySet<string>;
  onTick: (id: string, on: boolean) => void;
  films: ReadonlySet<string>;
  onFilm: (id: string, open: boolean) => void;
}

export function RunTable({ runs, bySample, operators, opened, onOpen, ticked, onTick, films, onFilm }: RunTableProps) {
  const body = useRef<HTMLTableSectionElement>(null);
  const rows = useMemo(() => listRows(runs, { bySample, open: films, now: new Date() }), [runs, bySample, films]);
  const listed = rows.some((row) => row.key === opened) ? opened : step(rows, null, 0);

  // Moved by a key: the focus goes along, and the list with it.
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    body.current?.querySelector<HTMLElement>(`[data-open="true"] button[data-name]`)?.focus();
  }, [opened]);

  const go = (id: string | null) => {
    if (id === null || id === opened) return;
    moved.current = true;
    onOpen(id);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    const row = rows.find((one): one is Extract<ListRow, { kind: "run" }> => one.kind === "run" && one.key === opened);
    const leaps: Record<string, number> = { ArrowDown: 1, ArrowUp: -1, PageDown: 10, PageUp: -10, Home: -rows.length, End: rows.length };
    const leap = leaps[event.key];
    if (leap !== undefined) go(step(rows, opened, leap));
    else if (event.key === " " && row && event.target instanceof HTMLElement && event.target.dataset.name) onTick(row.key, !ticked.has(row.key));
    else if (event.key === "ArrowRight" && row && row.run.spots.length > 0) onFilm(row.key, true);
    else if (event.key === "ArrowLeft" && row?.film) {
      onFilm(row.film, false);
      go(row.film);
    } else if (event.key === "ArrowLeft" && row && films.has(row.key)) onFilm(row.key, false);
    else return;
    event.preventDefault();
  };

  return (
    <table className={styles.runs} aria-label="Runs" onKeyDown={onKeyDown}>
      <thead>
        <tr>
          <th scope="col" aria-label="Compare" />
          <th scope="col">Time</th>
          <th scope="col">Sample</th>
          <th scope="col">
            <span className={styles.wide}>Measured with</span>
          </th>
          <th scope="col" data-figure="true">
            Result
          </th>
          <th scope="col">Ended</th>
          {operators ? (
            <th scope="col" className={styles.operator}>
              Operator
            </th>
          ) : null}
        </tr>
      </thead>
      <tbody ref={body}>
        {rows.map((row) =>
          row.kind === "heading" ? (
            <tr key={row.key} className={styles.heading}>
              <th scope="rowgroup" colSpan={operators ? 7 : 6}>
                {row.text}
              </th>
            </tr>
          ) : (
            <RunRow
              key={row.key}
              row={row}
              operators={operators}
              open={row.key === opened}
              reached={row.key === listed}
              onOpen={onOpen}
              ticked={ticked.has(row.key)}
              onTick={onTick}
              filmOpen={films.has(row.key)}
              onFilm={onFilm}
            />
          ),
        )}
      </tbody>
    </table>
  );
}

interface RunRowProps {
  row: Extract<ListRow, { kind: "run" }>;
  operators: boolean;
  open: boolean;
  /** The one row that Tab stops at. */
  reached: boolean;
  onOpen: (id: string) => void;
  ticked: boolean;
  onTick: (id: string, on: boolean) => void;
  filmOpen: boolean;
  onFilm: (id: string, open: boolean) => void;
}

function RunRow({ row, operators, open, reached, onOpen, ticked, onTick, filmOpen, onFilm }: RunRowProps) {
  const { run, time, film } = row;
  const { number, rest } = figureWords(run.figure);
  const tab = reached ? 0 : -1;
  const name = film === null ? run.sample : run.spot?.label || `Spot ${run.spot?.index}`;
  return (
    <tr data-open={open} data-again={row.again} data-spot={film !== null} data-counted={run.spot?.counted ?? true} onClick={() => onOpen(run.id)}>
      <td className={styles.tick} onClick={(event) => event.stopPropagation()}>
        <label>
          <input type="checkbox" checked={ticked} tabIndex={tab} aria-label={`Compare ${name}, ${time}`} onChange={(event) => onTick(run.id, event.target.checked)} />
        </label>
      </td>
      <td className={styles.time}>{time}</td>
      <td className={styles.sample}>
        <button type="button" data-name="true" tabIndex={tab} aria-current={open ? "true" : undefined}>
          <Shortened>{name}</Shortened>
        </button>
        {operators && film === null ? <span className={styles.who}>{run.operator ?? run.folder}</span> : null}
        <Note run={run} />
      </td>
      <td className={styles.mode}>
        {film === null ? (
          <span>
            <ModeIcon name={(run.mode ?? "results") as Movement} test={run.test !== null} />
            <span className={styles.wide}>{measuredWith(run)}</span>
          </span>
        ) : null}
      </td>
      <td className={styles.figure}>
        <b>{number}</b> <small>{rest}</small>
      </td>
      <td className={styles.ended}>
        {run.spots.length > 0 ? (
          <button
            type="button"
            tabIndex={tab}
            aria-expanded={filmOpen}
            onClick={(event) => {
              event.stopPropagation();
              onFilm(run.id, !filmOpen);
            }}
          >
            {endingOf(run).text}
          </button>
        ) : (
          <Note run={run} whole />
        )}
      </td>
      {operators ? <td className={styles.operator}>{run.operator ?? run.folder}</td> : null}
    </tr>
  );
}

/** How the run ended, or what is doubtful about its number. Not `whole`: only
 *  the doubt, for the row whose last columns have no room. */
function Note({ run, whole = false }: { run: RunEntry; whole?: boolean }) {
  const ending = endingOf(run);
  const doubts = run.doubts.join(", ");
  const said = doubts ? sentence(doubts) : ending.text;
  const flagged = doubts !== "" || ending.flagged;
  if (!whole && !flagged) return null;
  return (
    <span className={styles.note} data-flagged={flagged} data-brief={!whole}>
      {said}
    </span>
  );
}
