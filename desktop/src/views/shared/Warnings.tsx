// What the backend says about these settings without refusing them: what the
// run will warn about, and remarks on settings the tab has no field for.

import { Notice } from "../../components/ui";
import type { Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { describeIssue, offTheTab } from "../../lib/issueText";

export function Warnings({ mode, resolved }: { mode: Mode; resolved: Resolved | null }) {
  if (resolved === null) return null;
  const remarks = offTheTab(mode, resolved.issues).filter((issue) => issue.severity === "warning");
  const messages = [...resolved.warnings.map((w) => w.message), ...remarks.map((issue) => describeIssue(mode, issue))];
  return messages.map((message) => (
    <Notice key={message} tone="warn">
      {message}
    </Notice>
  ));
}
