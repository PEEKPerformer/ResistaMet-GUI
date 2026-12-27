// What a view is drawn on: the display and the strip under it, inside the
// shell's frame. The view gives the contents; the shell adds what holds on
// every view, so that no view has to: the edge that says what the output is
// doing, the questions a run waits on, what has gone wrong, and the log.

import { useContext, type ReactNode } from "react";
import { Incidents } from "../../app/incidents/Incidents";
import { LogDrawer } from "../../app/LogDrawer";
import { Question, takesDisplay } from "../../app/Questions";
import { useOutput } from "../../app/useOutput";
import { Display, edgeOf, Work, type DisplayProps } from "../../frame";
import type { PendingPrompt } from "../../lib/api";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { TestDisplay, TestPane, TestStrip } from "../tests/TestParts";
import styles from "./Stage.module.css";
import { RunContext } from "./useRun";

export interface StageProps extends Pick<DisplayProps, "pane" | "split" | "flush"> {
  /** The display's contents. */
  children: ReactNode;
  /** A SettingsStrip, or an AskedStrip while this view's run is going. */
  strip?: ReactNode;
  /** The questions this view asks itself, in its own place. */
  ownsPrompt?: PendingPrompt["kind"] | undefined;
  /** The view shows the result of the run just finished. Unless it says, it
   *  does until the next run. */
  done?: boolean | undefined;
}

export function Stage({ children, pane, split, flush, strip, ownsPrompt, done }: StageProps) {
  const { status, lastRunEnded } = useSession();
  const { logOpen } = useUi();
  const edge = edgeOf(useOutput().output);
  const pending = status?.pending_prompt ?? null;
  const prompt = pending?.kind === ownsPrompt ? null : pending;
  const covered = prompt !== null && takesDisplay(prompt);
  // On a named test's screen, what the test adds is drawn round the view.
  const run = useContext(RunContext);
  const finished = done ?? (run?.own === true && lastRunEnded?.ok === true);
  const named = run?.test ? ({ run, test: run.test, phase: run.running ? "running" : finished ? "done" : "ready" } as const) : null;
  return (
    <Work strip={named ? <TestStrip {...named}>{strip}</TestStrip> : strip} drawer={logOpen ? <LogDrawer /> : null}>
      {/* Out of sight under a question, not gone: what was typed in it stays. */}
      <div className={styles.view} hidden={covered}>
        <Display edge={edge} pane={named && pane ? <TestPane {...named}>{pane}</TestPane> : pane} split={split} flush={flush}>
          <Incidents />
          {named ? <TestDisplay {...named}>{children}</TestDisplay> : children}
        </Display>
      </div>
      {covered ? (
        <Display edge={edge} flush>
          <Question prompt={prompt} key={prompt.prompt_id} />
        </Display>
      ) : null}
      {prompt && !covered ? <Question prompt={prompt} key={prompt.prompt_id} /> : null}
    </Work>
  );
}
