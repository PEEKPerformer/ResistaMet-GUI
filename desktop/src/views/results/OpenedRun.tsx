// One run of the record: its result as its own screen showed it, and on demand
// its settings and everything its file says.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import { ResultCard } from "../../frame";
import type { RunDetail, RunEntry } from "../../generated/results";
import { reasonText } from "../../lib/apiError";
import { formatElapsed, sentence } from "../../lib/format";
import { readout } from "../../lib/readout";
import { dayAndTime } from "../../lib/results/rows";
import { basisOf, readingOfRun, statsOf, within } from "../../lib/results/stats";
import { counted, doubtsOf, endingOf, flagsIn, measuredWith, notebookLine, spreadText } from "../../lib/results/words";
import { changeRecord, useRecordState, type Face } from "../../state/record";
import { Key, Notice, Segmented } from "../../ui";
import { useUi } from "../../state/ui";
import { Steps } from "../tests/Steps";
import { FileHeader, RunSettings } from "./RunRecord";
import { FilmSpots } from "./FilmSpots";
import { RunPlot } from "./RunPlot";
import type { OpenedFile } from "./useRunFile";
import styles from "./results.module.css";

export interface OpenedRunProps {
  /** As the list has it, until its own file has been read. */
  run: RunEntry;
  file: OpenedFile;
  onOpen: (id: string) => void;
  /** What counts of it was changed. */
  onChanged?: () => void;
  /** Its file was handed over and is in none of the data folders. */
  given?: boolean;
}

export function OpenedRun({ run: listed, file: { detail, rows, problem }, onOpen, onChanged, given = false }: OpenedRunProps) {
  const { face } = useRecordState();
  const run = detail?.run ?? listed;
  const film = run.spots.length > 0;
  const { copied, copy, trouble, show } = useFileKeys(run);
  const summary = detail?.summary ?? null;
  const reading = readingOfRun(run, summary);
  const line = notebookLine(run, summary);
  const value = readout(reading, run.figure?.unit).text;
  const faces: { value: Face; label: string }[] = [
    { value: "plot", label: film ? "Spots" : run.mode === "sweep" ? "Curve" : run.mode === "vdp" ? "Wirings" : "Readings" },
    { value: "settings", label: "Settings" },
    ...(film ? [] : [{ value: "file" as const, label: "File header" }]),
  ];
  return (
    <>
      <ResultCard
        size="small"
        title={run.sample}
        note={[measuredWith(run), dayAndTime(run.started_at, new Date()), run.operator].filter(Boolean).join(", ")}
        reading={reading}
        unit={run.figure?.unit ?? ""}
        stats={film ? spreadOf(run) : statsOf(run, summary)}
        file={{ name: film ? counted(run.spots.length, "file") : run.name, note: [run.folder || (given ? "Not in the data folder" : ""), endNote(run)].filter(Boolean).join(". ") }}
        onOpenFolder={given ? undefined : show}
        onCopy={reading.value === null ? undefined : () => copy(value)}
        copied={copied === value}
      >
        <p className={styles.basis}>{basisOf(run)}</p>
        <Doubts run={run} detail={detail} />
        {onChanged ? <EnteredSteps run={run} end={within(summary, "end")} onChanged={onChanged} /> : null}
      </ResultCard>
      <div className={styles.faces}>
        <Segmented look="quiet" label="Shown of the run" options={faces} value={face === "file" && film ? "plot" : face} onChange={(next) => changeRecord({ face: next })} />
        <Key size="small" onClick={() => copy(line)}>
          {copied === line ? "Copied" : "Copy line"}
        </Key>
      </div>
      {trouble ? (
        <Notice tone="attention" title={trouble.title}>
          <code className={styles.path}>{trouble.path}</code>
        </Notice>
      ) : null}
      <div className={styles.face} data-face={face}>
        {face === "settings" ? (
          <RunSettings run={run} summary={summary} />
        ) : face === "file" && !film ? (
          <FileHeader rows={rows} summary={summary} />
        ) : film ? (
          <FilmSpots film={run} onOpen={onOpen} />
        ) : rows ? (
          <RunPlot run={run} rows={rows} key={run.id} />
        ) : problem ? (
          <Notice tone="attention" title="The readings could not be shown">
            <p>{problem}</p>
          </Notice>
        ) : run.state === "unreadable" || run.state === "going" ? null : (
          <p className={styles.quiet}>Reading {run.name}</p>
        )}
      </div>
    </>
  );
}

/** The steps set by hand, any of which may turn out to be mistyped. */
function EnteredSteps({ run, end, onChanged }: { run: RunEntry; end: unknown; onChanged: () => void }) {
  const api = useApi();
  const { username } = useUi();
  const [problem, setProblem] = useState<string | null>(null);
  const list = (name: string) => (within(end, `test_steps.${name}`) ?? []) as never[];
  if (list("value").length === 0 || username === null) return null;
  const change = (withdrawn: boolean) => (step: number) => {
    setProblem(null);
    api.changeStep(run.id, step, withdrawn, username).then(onChanged, (reason: unknown) => setProblem(reasonText(reason)));
  };
  return (
    <>
      <Steps steps={list("value").map((value, i) => ({ value, at_s: list("at_s")[i]!, withdrawn: list("withdrawn")[i] ?? null }))} unit={String(within(end, "test_steps.unit") ?? "")} onWithdraw={change(true)} onCount={change(false)} />
      {problem ? <Notice tone="attention" title={problem} /> : null}
    </>
  );
}

const spreadOf = (film: RunEntry) => (film.figure?.sd ? [{ label: "Between spots, SD", value: spreadText(film.figure.sd, film.figure.unit) }] : []);

function endNote(run: RunEntry): string {
  if (run.spots.length > 0) return "";
  const lasted = run.duration_s === null ? "" : ` after ${formatElapsed(run.duration_s)}`;
  return `${endingOf(run).text}${lasted}`;
}

/** What speaks against the number, in full where the list has a few words. */
function Doubts({ run, detail }: { run: RunEntry; detail: RunDetail | null }) {
  if (run.state === "going") return <Notice tone="attention" title="This run is still going" />;
  if (run.state === "unreadable") {
    return (
      <Notice tone="attention" title="The file could not be read">
        <p>{run.error}</p>
      </Notice>
    );
  }
  const invalid = within(detail?.summary, "result", "invalid_reason") ?? within(detail?.summary, "end", "test_result.reason");
  const fault = within(detail?.summary, "known_fault") as { doubt: string; explained: string } | undefined;
  const [first, ...others] = doubtsOf(run, detail?.summary ?? null);
  if (first === undefined) return null;
  return (
    <Notice tone="attention" title={[sentence(first), ...others].join(", ")}>
      {run.state === "cut_off" ? <p>The file has no end block: the run was cut off, or another program is still writing it.</p> : null}
      {typeof invalid === "string" && invalid && !run.doubts.includes(invalid) ? <p>{invalid}</p> : null}
      {fault && run.doubts.includes(fault.doubt) ? <p>{fault.explained}</p> : null}
      {flagsIn(detail?.summary ?? null).map((line) => (
        <p key={line}>{line}</p>
      ))}
    </Notice>
  );
}

function useFileKeys(run: RunEntry) {
  const api = useApi();
  const [copied, setCopied] = useState<string | null>(null);
  const [trouble, setTrouble] = useState<{ of: string; title: string; path: string } | null>(null);
  const failed = (title: string, path: string) => (reason: unknown) => setTrouble({ of: run.id, title: `${title}: ${reasonText(reason)}`, path });
  return {
    copied,
    copy: (text: string) => {
      setTrouble(null);
      navigator.clipboard.writeText(text).then(() => setCopied(text), failed("Not copied", text));
    },
    show: () => {
      setTrouble(null);
      api.showRun(run.id).catch(failed("The folder did not open", run.id));
    },
    trouble: trouble?.of === run.id ? trouble : null,
  };
}
