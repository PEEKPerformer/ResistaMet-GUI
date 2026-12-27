// The record of the lab's work: every run in the data folders with what it
// came out at, and beside the list the one that is open, or the ticked ones
// compared.

import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useApi } from "../../app/AppContext";
import type { RunDetail, RunList } from "../../generated/results";
import { reasonText } from "../../lib/apiError";
import { parseResistametCsv } from "../../lib/csv";
import { grouped } from "../../lib/continuous/figures";
import { findRun } from "../../lib/results/rows";
import { counted } from "../../lib/results/words";
import { setOpenedRun, useOpenedRun } from "../../state/openedRun";
import { changeRecord, LIST_MAX, PAGE, tick, useRecordState } from "../../state/record";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { Key, Notice, Segmented } from "../../ui";
import { Stage } from "../shared/Stage";
import { Comparison } from "./Comparison";
import { OpenedRun } from "./OpenedRun";
import { RunTable } from "./RunTable";
import { useRunFile } from "./useRunFile";
import { useRunList } from "./useRunList";
import styles from "./results.module.css";

export function ResultsView() {
  const { username } = useUi();
  const { lastRunEnded } = useSession();
  const asked = useRecordState();
  const { search, everyone, bySample, ticked, comparing } = asked;
  const { list, problem, retry } = useRunList(username, asked);
  const wanted = useOpenedRun();
  const [films, setFilms] = useState<ReadonlySet<string>>(new Set());
  const [given, setGiven] = useState<RunDetail | null>(null);

  // Another operator's record: what was open or ticked is not in it.
  const shownTo = useRef(username);
  useEffect(() => {
    if (shownTo.current === username) return;
    shownTo.current = username;
    setOpenedRun(null);
    setGiven(null);
    changeRecord({ ticked: [], comparing: false, search: "" });
  }, [username]);

  const runs = list?.runs ?? [];
  const opened = wanted ?? runs[0]?.id ?? null;
  // How often a run was changed here: its number is another one then.
  const [changes, setChanges] = useState(0);
  const file = useRunFile(given ? null : opened, `${lastRunEnded?.endedAt} ${changes}`);
  const run = findRun(runs, opened) ?? file.detail?.run ?? null;
  // A spot opened from elsewhere is under a film that is still closed.
  const film = runs.find((one) => one.spots.some((spot) => spot.id === opened))?.id;
  const open = useMemo(() => (film && !films.has(film) ? new Set([...films, film]) : films), [films, film]);

  const choose = useCallback((id: string) => {
    setGiven(null);
    setOpenedRun(id);
    changeRecord({ comparing: false });
  }, []);
  const onFilm = useCallback((id: string, on: boolean) => {
    setFilms((was) => {
      const next = new Set(was);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);
  const onTick = useCallback((id: string, on: boolean) => {
    setGiven(null);
    tick(id, on);
  }, []);
  const tickedSet = useMemo(() => new Set(ticked), [ticked]);

  const pane = given ? (
    <OpenedRun key={given.run.id} run={given.run} file={{ detail: given, rows: given.text === null ? null : parseResistametCsv(given.text), problem: null }} onOpen={choose} given />
  ) : comparing ? (
    <Comparison ids={ticked} onClear={() => changeRecord({ ticked: [], comparing: false })} />
  ) : run ? (
    <OpenedRun
      key={run.id}
      run={run}
      file={file}
      onOpen={choose}
      onChanged={() => {
        setChanges((n) => n + 1);
        retry();
      }}
    />
  ) : file.problem ? (
    <Notice tone="attention" title="The run could not be opened">
      <p>{file.problem}</p>
    </Notice>
  ) : null;

  const table = useRef<HTMLDivElement>(null);
  const intoTheList = (event: KeyboardEvent) => {
    if (event.key === "Escape" && search !== "") changeRecord({ search: "", limit: PAGE });
    else if (event.key === "ArrowDown") table.current?.querySelector<HTMLElement>('button[data-name][tabindex="0"]')?.focus();
    else return;
    event.preventDefault();
  };

  return (
    <Stage split="even" pane={<div className={styles.pane}>{pane}</div>}>
      <div className={styles.find}>
        <input
          type="search"
          className={styles.search}
          aria-label="Search runs"
          placeholder="Sample, operator, test or date"
          value={search}
          maxLength={200}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => changeRecord({ search: event.target.value, limit: PAGE })}
          onKeyDown={intoTheList}
        />
        <GivenFile onRead={setGiven} />
      </div>
      <div className={styles.arrange}>
        <Segmented
          look="quiet"
          label="Whose runs"
          options={[
            { value: "mine", label: "Mine" },
            { value: "everyone", label: "Everyone's" },
          ]}
          value={everyone ? "everyone" : "mine"}
          onChange={(value) => changeRecord({ everyone: value === "everyone", limit: PAGE })}
        />
        <Segmented
          look="quiet"
          label="Order"
          options={[
            { value: "time", label: "By time" },
            { value: "sample", label: "By sample" },
          ]}
          value={bySample ? "sample" : "time"}
          onChange={(value) => changeRecord({ bySample: value === "sample" })}
        />
        <p className={styles.count} role="status">
          {ticked.length === 1 ? "Tick another run to compare. " : null}
          {list ? <Count list={list} searching={search.trim() !== ""} /> : problem ? null : "Looking for runs"}
        </p>
        {ticked.length > 1 && (!comparing || given) ? (
          <Key
            size="small"
            onClick={() => {
              setGiven(null);
              changeRecord({ comparing: true });
            }}
          >
            Compare {ticked.length} runs
          </Key>
        ) : null}
      </div>
      {problem ? (
        <Notice tone="alarm" title="The runs could not be listed" action={<Key onClick={retry}>Try again</Key>}>
          <p>{problem}</p>
        </Notice>
      ) : null}
      {list && list.missing.length > 0 ? (
        <Notice tone="attention" title={`No folder at ${list.missing.join(" or ")}`}>
          <p>The first run makes it. If there were runs in it, its drive is not connected.</p>
        </Notice>
      ) : null}
      <div className={styles.list} ref={table}>
        {runs.length > 0 ? (
          <RunTable runs={runs} bySample={bySample} operators={everyone} opened={given ? null : opened} onOpen={choose} ticked={tickedSet} onTick={onTick} films={open} onFilm={onFilm} />
        ) : list && list.unread === 0 ? (
          <p className={styles.quiet}>{search.trim() ? "No run matches." : "No runs yet."}</p>
        ) : null}
        {list && list.total > runs.length ? (
          <p className={styles.more}>
            and {grouped(list.total - runs.length)} more
            {asked.limit < LIST_MAX ? (
              <Key size="small" onClick={() => changeRecord({ limit: asked.limit + PAGE })}>
                Show {Math.min(PAGE, list.total - runs.length)} more
              </Key>
            ) : (
              ", found by searching"
            )}
          </p>
        ) : null}
      </div>
    </Stage>
  );
}

function Count({ list: { total, files, unread }, searching }: { list: RunList; searching: boolean }) {
  const said = [
    searching ? `${counted(total, "run matches", "runs match")}` : counted(total, "run"),
    unread > 0 ? `${grouped(unread)} of ${counted(files, "file")} still to read` : "",
  ];
  return <>{said.filter(Boolean).join(", ")}</>;
}

/** A data file from anywhere on this PC. The picker is the system's; what is
 *  picked is read here and shown, and stays where it is. */
function GivenFile({ onRead }: { onRead: (detail: RunDetail) => void }) {
  const api = useApi();
  const input = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<{ name: string; reason: string } | null>(null);
  const read = (file: File) => {
    setProblem(null);
    api.readGiven(file).then(onRead, (reason: unknown) => setProblem({ name: file.name, reason: reasonText(reason) }));
  };
  return (
    <>
      <Key size="small" onClick={() => input.current?.click()}>
        Open a file
      </Key>
      <input
        ref={input}
        type="file"
        hidden
        accept=".csv,.gz,.h5"
        aria-label="A data file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) read(file);
        }}
      />
      {problem ? (
        <p className={styles.refused} role="alert">
          {problem.name}: {problem.reason}
        </p>
      ) : null}
    </>
  );
}
