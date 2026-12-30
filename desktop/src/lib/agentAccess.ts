// What the "Allow AI agents" switch cannot say by itself. The switch is the
// stored setting; GET /agents is what is in force, and the two differ when
// the backend was started with --allow-agents or another backend holds the
// agents' connection file (docs/api-reference.md, Agent access).

/** What was in force, asked while `stored` was the saved allow_agents. */
export interface InForce {
  stored: unknown;
  enabled: boolean;
}

/** The line under the switch, or null when the switch tells the truth or
 *  what is in force is unknown, as it is for an answer from before `stored`,
 *  the saved allow_agents, was changed. */
export function agentAccessNote(stored: unknown, inForce: InForce | null): string | null {
  if (inForce === null || inForce.stored !== stored) return null;
  const { enabled } = inForce;
  const storedOn = stored === true;
  if (enabled && !storedOn) return "On for this session (started with --allow-agents)";
  if (!enabled && storedOn) return "Off: another ResistaMet backend is serving agents";
  return null;
}
