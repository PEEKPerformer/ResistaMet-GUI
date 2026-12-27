// When a run asks before its output turns on, and whether this operator is
// being asked at all. Not being asked is only ever chosen at the question,
// with the voltage and the sample in view; here it is said, and ended.

import { VOLTAGE } from "../../lib/profileFields";
import { silencedUpTo, unsilenced, type SilenceAbout } from "../../lib/safetySilence";
import { Key, Notice } from "../../ui";
import { useForm } from "./form";
import { FieldSection } from "./Section";

const TOUCH_SAFE_V = 30;

export function Voltage() {
  const { valueOf, set, state } = useForm();
  const threshold = Number(valueOf("measurement", "safety_voltage_warn_v"));
  const stored = state.stored?.measurement ?? {};
  const upTo = silencedUpTo(stored, "voltage_warn", Date.now());
  const leadsUpTo = silencedUpTo(stored, "sense_lead", Date.now());
  const at = `${threshold} V`;
  return (
    <FieldSection
      title="Voltage warning"
      note={
        threshold === 0
          ? `A run ${state.username} starts turns its output on without asking, at any voltage.`
          : `A run of ${state.username} that can put ${upTo !== null && upTo >= threshold ? `more than ${upTo} V` : `${at} or more`} on the leads asks before its output turns on.`
      }
      groups={[{ stored: "measurement", model: "SafetySettings", specs: VOLTAGE }]}
    >
      <Silenced about="voltage_warn" who={state.username} volts={upTo} onAsk={() => set(unsilenced("voltage_warn"))} />
      <Silenced about="sense_lead" who={state.username} volts={leadsUpTo} onAsk={() => set(unsilenced("sense_lead"))} />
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

function Silenced({ about, who, volts, onAsk }: { about: SilenceAbout; who: string | null; volts: number | null; onAsk: () => void }) {
  if (volts === null) return null;
  const leads = about === "sense_lead";
  return (
    <Notice tone="attention" title={`${who} is not asked ${leads ? "about lost sense leads" : "again"} today, up to ${volts} V`} action={<Key kind="primary" onClick={onAsk}>Ask again</Key>}>
      <p>{leads ? "A 4-wire voltage sweep starts without the question." : "Chosen at the question before a run."}</p>
    </Notice>
  );
}
