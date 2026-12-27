// What has gone wrong with a run or with the link to it, and what somebody
// else has changed, on every view, at the top of the display: what happened,
// whether the output may be on, what is kept, and the key that goes on from
// there. What may be dangerous comes first.

import { contactOf } from "../../lib/contact";
import { runGoing } from "../../lib/runState";
import { useSession } from "../../state/session";
import { Notice } from "../../ui";
import { useShell } from "../shell";
import { AgentChangedSettings } from "./AgentChangedSettings";
import { BackendGone, ReadingsStopped, RunOutOfReach } from "./Contact";
import { CutOff } from "./CutOff";
import { FailedRun } from "./FailedRun";
import styles from "./Incidents.module.css";
import { OutputLeftOn } from "./OutputLeftOn";
import { RunWarnings } from "./RunWarnings";

export function Incidents() {
  const session = useSession();
  const { stop, commands } = useShell();
  const { status } = session;
  const contact = contactOf(session);
  const lost = contact === "lost";
  return (
    <div className={styles.incidents}>
      {stop.error ? (
        <Notice tone="alarm" title="Stop did not get through. Turn the output off at the instrument.">
          {stop.error}
        </Notice>
      ) : null}
      {lost && runGoing(status) ? <RunOutOfReach /> : null}
      {lost && !runGoing(status) ? <BackendGone /> : null}
      {contact === "stream-down" && runGoing(status) ? <ReadingsStopped /> : null}
      {lost ? null : (status?.output_may_be_on ?? []).map((output) => <OutputLeftOn key={output.address} {...output} />)}
      <CutOff />
      <FailedRun />
      <RunWarnings />
      {commands.error ? <Notice tone="attention" title={commands.error} /> : null}
      {status?.mode === "sweep" && status.state === "stopping" ? (
        <Notice tone="attention" title="The instrument finishes the leg it is on, then turns the output off." />
      ) : null}
      <AgentChangedSettings />
    </div>
  );
}
