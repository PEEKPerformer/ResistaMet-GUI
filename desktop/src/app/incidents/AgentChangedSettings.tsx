// An AI agent has changed the operator's profile: what was there and what is
// there now, until they have seen it. The next run would use it.

import { settingName, settingValue } from "../../lib/settingWords";
import { seeChanges, useAgentChanges } from "../../state/agentChanges";
import { useUi } from "../../state/ui";
import { Key, Notice } from "../../ui";
import styles from "./AgentChangedSettings.module.css";

export function AgentChangedSettings() {
  const { username } = useUi();
  const unseen = useAgentChanges().unseen[username ?? ""];
  if (username === null || unseen === undefined) return null;
  const title = unseen.changes.length === 0 ? `An AI agent added the operator ${username}` : "An AI agent changed your settings";
  return (
    <Notice tone="attention" title={title} action={<Key onClick={() => seeChanges(username)}>Seen</Key>}>
      <ul className={styles.changes}>
        {unseen.changes.map(({ section, key, was, now }) => (
          <li key={`${section}.${key}`}>
            {settingName(key)} {settingValue(key, was)}, now <b>{settingValue(key, now)}</b>
          </li>
        ))}
      </ul>
    </Notice>
  );
}
