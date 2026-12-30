// An output that was turned on and never read back off: its run lost the link,
// or the program that ran it died, this one or another. The backend remembers
// it over a crash and lists it until the instrument or a person says that it
// is off (docs/api-reference.md, An output left on). Or one that was on when it was asked,
// by a hand at the front panel or by another program.

import { useState } from "react";
import type { OutputInDoubt } from "../../generated/session";
import { reasonText } from "../../lib/apiError";
import { HELP } from "../../lib/documentation";
import { clockTime } from "../../lib/format";
import { setIdentifiedInstrument } from "../../state/session";
import { Key, Notice } from "../../ui";
import { useApi } from "../AppContext";
import { DocumentationLink } from "../DocumentationLink";

export function OutputLeftOn({ address, since }: OutputInDoubt) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const attempt = async (what: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await what();
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };
  // Identify turns an output in doubt off, and says so only once the
  // instrument has confirmed it.
  const turnOff = () =>
    attempt(async () => {
      setIdentifiedInstrument(await api.identify(address));
      const { output_may_be_on: left = [] } = await api.status();
      if (left.some((output) => output.address === address)) throw new Error("The instrument answered and did not confirm that it is off.");
    });

  return (
    <Notice
      tone="alarm"
      title={`Output of ${address} may still be on. Check the front panel.`}
      action={
        <>
          <Key disabled={busy} onClick={() => void turnOff()}>
            {busy ? "Asking the instrument" : "Turn it off"}
          </Key>
          <Key disabled={busy} onClick={() => void attempt(() => api.outputChecked(address))}>
            I checked, it is off
          </Key>
        </>
      }
    >
      {error ?? (since === null ? "It is not known what turned it on." : `Turned on ${when(since)} and never read back off.`)}{" "}
      <DocumentationLink place={HELP.outputLeftOn}>What to do</DocumentationLink>
    </Notice>
  );
}

/** "at 14:31:52", with the day when that was not today. */
function when(since: number): string {
  const at = new Date(since * 1000);
  const today = at.toDateString() === new Date().toDateString();
  return `${today ? "" : `on ${at.toLocaleDateString()} `}at ${clockTime(since * 1000)}`;
}
