// The rail, filled from the registry: every view, the log, and who is
// measuring. Ctrl or Cmd and a digit opens the views in the rail's order.

import { useEffect } from "react";
import { Rail, type RailGroup } from "../frame";
import { runGoing } from "../lib/runState";
import { runView } from "../lib/runTitle";
import { viewIndexForKey } from "../lib/viewKeys";
import { useSimulated } from "../shell/useSimulated";
import { useSession } from "../state/session";
import { setLogOpen, setView, useUi, type View } from "../state/ui";
import { VIEWS, type ViewGroup } from "../views/registry";
import { useModifierHeld } from "./useModifierHeld";

const inGroup = (group: ViewGroup) => VIEWS.filter((view) => view.group === group);
const GROUPS: readonly RailGroup<View>[] = [
  { label: "Tests", tests: true, entries: inGroup("tests") },
  { label: "Manual", entries: inGroup("manual") },
].filter(({ entries }) => entries.length > 0);
const REVIEW = inGroup("review");

export function AppRail({ onChangeOperator }: { onChangeOperator: () => void }) {
  const ui = useUi();
  const { status, runs } = useSession();
  const going = runGoing(status);
  const simulated = useSimulated();
  const digits = useModifierHeld();

  useEffect(() => {
    // An open dialog keeps the keyboard, so this waits for it.
    const onKey = (e: KeyboardEvent) => {
      const index = viewIndexForKey(e, VIEWS.length);
      if (index === null) return;
      e.preventDefault();
      setView(VIEWS[index]!.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <Rail
      groups={GROUPS}
      foot={REVIEW}
      log={{ open: ui.logOpen, onToggle: () => setLogOpen(!ui.logOpen) }}
      current={ui.view}
      live={going ? runView(status!, VIEWS) : null}
      onGo={setView}
      digits={digits}
      simulated={simulated}
      // A run is filed under the operator it was started by, to its end.
      operator={going ? { name: runs.going?.user ?? ui.username } : { name: ui.username, onChange: onChangeOperator }}
    />
  );
}
