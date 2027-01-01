// Once a year: this instrument has not been checked. One answer is enough, for
// everybody who measures with it.

import type { InstrumentRecord } from "../../generated/self_test";
import { dueText } from "../../lib/selfTest";
import { setInstrumentRecord, useInstrumentRecord } from "../../state/selfTest";
import { showPlace, usePlace } from "../../state/settingsPlace";
import { useSession } from "../../state/session";
import { setView, useUi } from "../../state/ui";
import { Key, Notice } from "../../ui";
import { useAsk } from "../../views/settings/useAsk";
import { useApi } from "../AppContext";

export function SelfTestDue() {
  const record = useInstrumentRecord();
  const { status, instrument } = useSession();
  const { view, username } = useUi();
  const there = usePlace() === "selftest" && view === "settings";
  const api = useApi();
  const { busy, error, ask } = useAsk();
  if (!record?.remind || instrument === null || username === null || status?.state !== "idle" || there) return null;
  const answer = (said: "later" | "never") =>
    void ask(said, async () => setInstrumentRecord((await api.answerReminder(username, said)) as InstrumentRecord | null));
  return (
    <Notice
      tone="attention"
      title={`A self-test of this ${instrument.model ?? "instrument"} is due`}
      action={
        <>
          <Key
            onClick={() => {
              showPlace("selftest");
              setView("settings");
            }}
          >
            Self-test
          </Key>
          <Key disabled={busy !== null} onClick={() => answer("later")}>
            In a month
          </Key>
          <Key disabled={busy !== null} onClick={() => answer("never")}>
            Don&rsquo;t ask again
          </Key>
        </>
      }
    >
      <p>{error ?? dueText(record)}</p>
    </Notice>
  );
}
