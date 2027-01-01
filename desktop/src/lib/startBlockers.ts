// Why Start is off. A view offers Start exactly when this list is empty, and
// shows the list when it is not, so the button is never dead without a word.

import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";
import { describeIssue } from "./issueText.ts";
import { runGoing, usedElsewhere } from "./runState.ts";
import { runTitle } from "./runTitle.ts";
import type { SettingsCheck } from "./settingsCheck";

export interface Blocker {
  text: string;
  /** Offered when trying again may be all it takes. */
  retry?: () => void;
  /** Usually over by itself within a moment. */
  passing?: boolean;
  /** What the person did, or has yet to do, that it is over with: Start is
   *  ready sooner then. */
  over?: "typing" | "checking";
}

export interface StartFacts {
  mode: Mode;
  /** This window is asking who is at the address; the backend's state says it
   *  too, up to a poll later. */
  asking: boolean;
  /** This window is having the leads measured. */
  measuringLeads: boolean;
  /** Whether the backend answers; null before the first reply. */
  reachable: boolean | null;
  session: (Pick<SessionStatus, "state" | "mode"> & Partial<Pick<SessionStatus, "test" | "in_use_elsewhere">>) | null;
  /** Where the run would look for the instrument; null while the settings are
   *  not read. */
  address: string | null;
  username: string | null;
  sampleName: string;
  check: SettingsCheck;
  /** `check` is of the values before the last change. */
  changed: boolean;
  retryCheck: () => void;
  /** Text on screen that a field refused: the run would use another number. */
  refused: readonly { label: string; reason: string }[];
}

const CHECKING = "The settings are being checked.";

export function startBlockers(facts: StartFacts): Blocker[] {
  if (facts.reachable === false) return [{ text: "The measurement backend is not answering." }];
  if (facts.reachable === null) return [{ text: "The measurement backend has not answered yet.", passing: true }];
  if (facts.asking || facts.session?.state === "identifying") return [{ text: "The instrument is being identified.", passing: true }];
  if (facts.measuringLeads || facts.session?.state === "nulling") return [{ text: "The leads are being measured.", passing: true }];
  if (facts.session?.state === "self_testing") return [{ text: "The self-test is going.", passing: true }];
  if (runGoing(facts.session)) {
    const { mode, test = null } = facts.session!;
    return [{ text: mode ? `The ${runTitle({ mode, test })} run has to end first.` : "The run has to end first." }];
  }
  if (usedElsewhere(facts.session, facts.address) !== null) return [{ text: "Another ResistaMet is using the instrument." }];

  const blockers: Blocker[] = [];
  if (facts.username === null) blockers.push({ text: "Choose the operator." });
  if (facts.sampleName.trim() === "") blockers.push({ text: "Name the sample.", over: "typing" });
  blockers.push(...facts.refused.map(({ label, reason }) => ({ text: `${label}: ${reason}` })));
  if (facts.username !== null) blockers.push(...(facts.changed ? [{ text: CHECKING, passing: true, over: "checking" as const }] : checkBlockers(facts)));
  return blockers;
}

function checkBlockers({ mode, check, retryCheck }: StartFacts): Blocker[] {
  switch (check.state) {
    case "waiting":
      return [{ text: CHECKING, passing: true }];
    case "failed":
      return [{ text: `The settings could not be checked. ${check.reason}`, retry: retryCheck }];
    case "answered": {
      if (check.resolved.ok) return [];
      const errors = check.resolved.issues.filter((issue) => issue.severity === "error");
      if (errors.length === 0) return [{ text: "The backend refuses these settings." }];
      return errors.map((issue) => ({ text: describeIssue(mode, issue) }));
    }
  }
}
