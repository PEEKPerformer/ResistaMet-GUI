// When a run asks before its output turns on, and whether this operator is
// being asked at all. Not being asked is only ever chosen at the question,
// with the voltage and the sample in view; here it is said, and ended.

import { VOLTAGE } from "../../lib/profileFields";
import { timedSilenceEnd, UNSILENCED } from "../../lib/safetySilence";
import { Key, Notice } from "../../ui";
import { useForm } from "./form";
import { FieldSection } from "./Section";

const TOUCH_SAFE_V = 30;

export function Voltage() {
  const { valueOf, set, state } = useForm();
  const threshold = Number(valueOf("measurement", "safety_voltage_warn_v"));
  const always = valueOf("measurement", "safety_voltage_warn_silenced") === true;
  const stored = state.stored?.measurement ?? {};
  const until = timedSilenceEnd(stored, Date.now());
  const leads = timedSilenceEnd(stored, Date.now(), "safety_sense_lead_silenced_until");
  const time = (end: Date) => end.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  const askAgain = () => set(Object.entries(UNSILENCED).map(([key, value]) => ({ section: "measurement", key, value })));
  const at = `${threshold} V`;
  return (
    <FieldSection
      title="Voltage warning"
      note={
        always || until || threshold === 0
          ? `A run ${state.username} starts turns its output on without asking, at any voltage.`
          : `A run of ${state.username} that can put ${at} or more on the leads asks before its output turns on.`
      }
      groups={[{ stored: "measurement", model: "SafetySettings", specs: VOLTAGE }]}
    >
      {always || until ? (
        <Notice
          tone="attention"
          title={always ? `${state.username} is not asked` : `${state.username} is not asked until ${time(until!)}`}
          action={<Key kind="primary" onClick={askAgain}>Ask again</Key>}
        >
          <p>Chosen at the question before a run.</p>
        </Notice>
      ) : leads ? (
        <Notice
          tone="attention"
          title={`${state.username} is not asked about sense leads until ${time(leads)}`}
          action={<Key kind="primary" onClick={askAgain}>Ask again</Key>}
        >
          <p>A 4-wire voltage sweep starts without the question.</p>
        </Notice>
      ) : null}
      {/* What it will be once they are asked again, too. */}
      {threshold > TOUCH_SAFE_V || threshold === 0 ? (
        <Notice tone="attention" title={threshold === 0 ? "No voltage is asked about" : `${TOUCH_SAFE_V} V to ${at} is not asked about`}>
          <p>The default asks from {TOUCH_SAFE_V} V.</p>
        </Notice>
      ) : null}
      <p>A run an AI agent starts always asks, from {Math.min(threshold || TOUCH_SAFE_V, TOUCH_SAFE_V)} V.</p>
    </FieldSection>
  );
}
