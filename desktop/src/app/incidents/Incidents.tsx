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
import { BackendGone, ReadingsLate, ReadingsStopped, RunOutOfReach } from "./Contact";
import { CutOff } from "./CutOff";
import { FailedRun } from "./FailedRun";
import styles from "./Incidents.module.css";
import { OutputLeftOn } from "./OutputLeftOn";
import { RunWarnings } from "./RunWarnings";
import { SelfTestDue } from "./SelfTestDue";

export function Incidents() {
  const session = useSession();
  const { commands } = useShell();
  const { status } = session;
  const contact = contactOf(session);
  const lost = contact === "lost";
  return (
    <div className={styles.incidents}>
      {lost && runGoing(status) ? <RunOutOfReach /> : null}
      {lost && !runGoing(status) ? <BackendGone /> : null}
      {contact === "stream-down" && runGoing(status) ? <ReadingsStopped /> : null}
      {contact === "live" && (status?.state === "running" || status?.state === "stopping") ? <ReadingsLate key={status.run_id} /> : null}
      {lost ? null : (status?.output_may_be_on ?? []).map((output) => <OutputLeftOn key={output.address} {...output} />)}
      <CutOff />
      <FailedRun />
      <RunWarnings />
      {commands.error ? <Notice tone="attention" title={commands.error} /> : null}
      <AgentChangedSettings />
      <SelfTestDue />
    </div>
  );
}
