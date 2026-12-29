// The backend does not answer, during a run or with none; or it does, and its
// readings do not get here; or there are none.

import { useEffect, useState } from "react";
import { LostContact } from "../../frame";
import { clockTime, fileName, formatElapsed } from "../../lib/format";
import { silentFor } from "../../lib/silence";
import { getLatest, useLatestSample } from "../../state/samples";
import { noteSeenOff, runPanelSettings, useSession } from "../../state/session";
import { Key, Notice } from "../../ui";
import { useServices } from "../AppContext";
import { useNow } from "../useNow";

/** The backend is polled at this rate anyway (AppContext). */
const TRYING = "Trying again every 2 s.";

export function RunOutOfReach() {
  const latest = useLatestSample();
  const { runs, seenOffAt } = useSession();
  const file = fileName(runs.going?.path);
  const kept = file ? `Its rows are in ${file}.` : "No data file had been reported.";
  const at = latest ? formatElapsed(latest.elapsedS) : null;
  if (seenOffAt !== null) {
    return (
      <Notice tone="attention" title={`Lost contact${at === null ? "" : ` at ${at}`}. You saw the output off at ${clockTime(seenOffAt)}.`}>
        {kept} {TRYING}
      </Notice>
    );
  }
  return <LostContact at={at} kept={kept} trying={TRYING} onSeenOff={() => noteSeenOff(Date.now())} />;
}

export function BackendGone() {
  const { retryConnection } = useServices();
  const [busy, setBusy] = useState(false);
  const retry = () => {
    setBusy(true);
    void retryConnection().finally(() => setBusy(false));
  };
  return (
    <Notice
      tone="attention"
      title="The measurement backend is not answering."
      action={
        <Key disabled={busy} onClick={retry}>
          {busy ? "Trying" : "Try now"}
        </Key>
      }
    >
      Nothing can start until it does. {TRYING}
    </Notice>
  );
}

/** Longer than the stream takes to come back by itself. */
const STREAM_DOWN_MS = 4000;

/** The status still comes, so a number that has stopped moving looks like a
 *  steady sample. */
export function ReadingsStopped() {
  const [lasting, setLasting] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLasting(true), STREAM_DOWN_MS);
    return () => clearTimeout(timer);
  }, []);
  if (!lasting) return null;
  return (
    <Notice tone="attention" title="New readings are not reaching this window.">
      The run goes on, and its file has them.
    </Notice>
  );
}

/** For as long as a run is measuring, or has been told to stop and has not:
 *  whether its readings still come. */
export function ReadingsLate() {
  const [runningSince] = useState(Date.now);
  const now = useNow(true);
  const session = useSession();
  const { status, energizedRun, log } = session;
  if (status === null || status.mode === null) return null;
  const stopping = status.state === "stopping";
  // It has turned its output off and only has its file to close, which takes
  // a while for a run of days.
  if (stopping && log.filter(({ code }) => code === "settling" || code === "output_off").at(-1)?.code === "output_off") return null;
  const settling = energizedRun === status.run_id ? log.filter(({ code }) => code === "settling").at(-1) : undefined;
  const missing = silentFor(
    {
      status,
      settings: runPanelSettings(session, status.mode) ?? {},
      settlingSince: settling === undefined ? null : settling.t * 1000,
      runningSince,
      latest: getLatest(),
    },
    now,
  );
  if (missing === null) return null;
  return (
    <Notice tone="attention" title={`No reading for ${formatElapsed(missing)}, with the output on.`}>
      The instrument, the drive with the data file or this PC holds the run up. {stopping ? "Stop has not ended it: turn" : "If Stop does not end it, turn"} the output off at the front panel.
    </Notice>
  );
}
