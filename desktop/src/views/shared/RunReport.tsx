// What the instrument says it is doing, for the pane of any view while its run
// goes: solid where it has said so, dashed where it was only asked.

import { Reported } from "../../frame";
import type { Mode } from "../../generated/settings";
import { askFor } from "../../instrument/plane/fromBackend";
import { limitText } from "../../instrument/plane/planeWords";
import { contactOf } from "../../lib/contact";
import { askedState, reportedItems, reportedWhen } from "../../lib/reported";
import { useRunFacts } from "../../state/runFacts";
import { useReadableSample } from "../../state/samples";
import { useSession } from "../../state/session";

interface Props {
  mode: Mode;
  settings: Readonly<Record<string, unknown>>;
  /** The last reading's flag, where the mode's readings are not samples. */
  flag?: string | null;
}

export function RunReport({ mode, settings, flag }: Props) {
  const session = useSession();
  const facts = useRunFacts(session.status?.run_id ?? null);
  const latest = useReadableSample();
  const sample = latest?.mode === mode ? latest : null;
  // Once readings stop, what was reported is a report no more.
  const live = contactOf(session) === "live";
  const ask = askFor(mode, settings);
  return (
    <Reported
      when={reportedWhen(facts, live, sample?.count ?? 0)}
      items={reportedItems({
        asked: facts.asked ?? askedState(mode, settings),
        report: live ? facts.report : null,
        flag: live ? (flag ?? sample?.compliance ?? null) : null,
        limit: ask && limitText(ask),
      })}
    />
  );
}
