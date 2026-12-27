// What can be done with a finished run's file and value.

import { useState } from "react";
import { useApi } from "../../app/AppContext";

export interface ResultFileActions {
  name: string | null;
  folder: string | null;
  /** Shows the file in the system's file manager. Absent without a file. */
  onOpenFolder: (() => void) | undefined;
  /** The text last copied has reached the clipboard. */
  copied: boolean;
  copy: (text: string) => void;
  /** Why the last of these did not work. */
  problem: string | null;
}

export function useResultFile(path: string | null): ResultFileActions {
  const api = useApi();
  const [copiedText, setCopiedText] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const failed = (what: string) => (reason: unknown) => setProblem(`${what}: ${reason instanceof Error ? reason.message : String(reason)}`);
  const parts = path?.split(/[\\/]/) ?? [];
  const copy = (text: string) => {
    setProblem(null);
    navigator.clipboard.writeText(text).then(() => setCopiedText(path), failed("Not copied"));
  };
  return {
    name: parts.at(-1) ?? null,
    folder: parts.slice(0, -1).join("/") || null,
    onOpenFolder:
      path === null
        ? undefined
        : () => {
            setProblem(null);
            void api.showRun(path).catch(failed("The folder did not open"));
          },
    copied: copiedText !== null && copiedText === path,
    copy,
    problem,
  };
}
