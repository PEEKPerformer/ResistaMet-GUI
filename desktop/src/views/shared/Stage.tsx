// What a view is drawn on: the display and the strip under it, inside the
// shell's frame. The view gives the contents; the shell adds what holds on
// every view, so that no view has to: the edge that says what the output is
// doing, the questions a run waits on, what has gone wrong, and the log.

import type { ReactNode } from "react";
import { Incidents } from "../../app/incidents/Incidents";
import { LogDrawer } from "../../app/LogDrawer";
import { Question, takesDisplay } from "../../app/Questions";
import { useOutput } from "../../app/useOutput";
import { Display, edgeOf, Work, type DisplayProps } from "../../frame";
import type { PendingPrompt } from "../../lib/api";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import styles from "./Stage.module.css";

export interface StageProps extends Pick<DisplayProps, "pane" | "split" | "flush"> {
  /** The display's contents. */
  children: ReactNode;
  /** A SettingsStrip, or an AskedStrip while this view's run is going. */
  strip?: ReactNode;
  /** The questions this view asks itself, in its own place. */
  ownsPrompt?: PendingPrompt["kind"] | undefined;
}

export function Stage({ children, pane, split, flush, strip, ownsPrompt }: StageProps) {
  const { status } = useSession();
  const { logOpen } = useUi();
  const edge = edgeOf(useOutput().output);
  const pending = status?.pending_prompt ?? null;
  const prompt = pending?.kind === ownsPrompt ? null : pending;
  const covered = prompt !== null && takesDisplay(prompt);
  return (
    <Work strip={strip} drawer={logOpen ? <LogDrawer /> : null}>
      {/* Out of sight under a question, not gone: what was typed in it stays. */}
      <div className={styles.view} hidden={covered}>
        <Display edge={edge} pane={pane} split={split} flush={flush}>
          <Incidents />
          {children}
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
