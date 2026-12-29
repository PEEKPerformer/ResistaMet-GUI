// Whether AI agents may connect to this PC, and how far a run of theirs goes.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { agentAccessNote, type InForce } from "../../lib/agentAccess";
import { AGENT_LIMITS, ALLOW_AGENTS } from "../../lib/profileFields";
import { Key, Switch } from "../../ui";
import { Fields, useReset } from "./Fields";
import { useForm } from "./form";
import { Group, Section } from "./Section";
import styles from "./settings.module.css";

const LIMITS = { stored: "agent_limits", model: "AgentLimitSettings", specs: AGENT_LIMITS };

export function Agents() {
  const api = useApi();
  const { state, valueOf, set } = useForm();
  const { count, reset } = useReset([LIMITS]);
  /** What is in force, which is not always what is stored. */
  const [inForce, setInForce] = useState<InForce | null>(null);
  const allowed = state.stored?.measurement?.[ALLOW_AGENTS.key];
  useEffect(() => void api.agents().then(({ enabled }) => setInForce({ stored: allowed, enabled }), () => setInForce(null)), [api, allowed]);
  const note = agentAccessNote(allowed, inForce);
  return (
    <Section title="AI agents" note="For this PC, whoever is measuring.">
      {/* Also during a run: a person must be able to turn agents out then. */}
      <Switch
        label={ALLOW_AGENTS.label}
        checked={valueOf("measurement", ALLOW_AGENTS.key) === true}
        onChange={(value) => set([{ section: "measurement", key: ALLOW_AGENTS.key, value }])}
      />
      {note ? <p>{note}</p> : null}
      <Group title="The most a run of theirs may put on the sample">
        {/* Not beside its name: the note and the key would take the fields' room. */}
        <div className={styles.stack}>
          <Fields {...LIMITS} />
          <p>Left empty, the instrument's own limit holds. A run a person starts is never held to these.</p>
          {count > 0 ? (
            <div>
              <Key size="small" onClick={reset}>
                Back to defaults
              </Key>
            </div>
          ) : null}
        </div>
      </Group>
    </Section>
  );
}
