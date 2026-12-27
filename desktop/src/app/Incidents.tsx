// What has gone wrong with a run or with the link to it, on every view, at the
// top of the display: what happened, whether the output may be on, what is
// kept, and the one key that goes on from there.

import { useState } from "react";
import { LostContact } from "../frame";
import { contactOf } from "../lib/contact";
import { formatElapsed } from "../lib/format";
import { runName } from "../lib/runRecord";
import { runGoing } from "../lib/runState";
import { dismissCutOff, dismissOutputNotice, useSession } from "../state/session";
import { useLatestSample } from "../state/samples";
import { Key, Notice } from "../ui";
import { useServices } from "./AppContext";
import styles from "./Incidents.module.css";
import { useShell } from "./shell";

export function Incidents() {
  const session = useSession();
  const { stop, commands } = useShell();
  const { status, runs, outputUnverified } = session;
  const lost = contactOf(session) === "lost";
  const going = runGoing(status);
  return (
    <div className={styles.incidents}>
      {stop.error ? (
        <Notice tone="alarm" title="Stop did not get through. Turn the output off at the instrument.">
          {stop.error}
        </Notice>
      ) : null}
      {lost ? going ? <RunOutOfReach /> : <BackendGone /> : null}
      {runs.cutOff ? (
        <Notice tone="attention" title={`The ${runName(runs.cutOff)} was cut off when the measurement backend stopped.`} action={<Key onClick={dismissCutOff}>Seen</Key>}>
          {runs.cutOff.path ? `Rows up to then: ${runs.cutOff.path}` : "No data file had been reported for it."}
        </Notice>
      ) : null}
      {outputUnverified && !lost ? (
        <Notice tone="alarm" title="Output may still be on: check the front panel." action={<Key onClick={dismissOutputNotice}>Output is off, I checked</Key>}>
          The next connection turns it off.
        </Notice>
      ) : null}
      {commands.error ? <Notice tone="attention" title={commands.error} /> : null}
      {status?.mode === "sweep" && status.state === "stopping" ? (
        <Notice tone="attention" title="The instrument finishes the leg it is on, then turns the output off." />
      ) : null}
    </div>
  );
}

function RunOutOfReach() {
  const latest = useLatestSample();
  const { runs } = useSession();
  const kept = runs.going?.path ? `Its rows are in ${fileName(runs.going.path)}.` : "";
  return <LostContact at={latest ? formatElapsed(latest.elapsedS) : null} kept={kept} trying="Trying again every 2 s." />;
}

function BackendGone() {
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
      Nothing can start until it does.
    </Notice>
  );
}

const fileName = (path: string): string => path.split(/[\\/]/).at(-1)!;
