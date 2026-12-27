// A question can be answered once it has been on screen for a moment. The key
// that measures stands where Start and the last Measure stood, and Enter
// presses it: the second half of a double press must not say that leads were
// moved which nobody has touched.

import { useEffect, useState } from "react";

/** Longer than the drawing takes to move the leads (--time-lead), and far
 *  shorter than hands do. */
const MOMENT_MS = 1500;

/** Counted afresh for each question, and when the view is opened on it. */
export function useSettled(question: string | null): boolean {
  const [settled, setSettled] = useState<string | null>(null);
  useEffect(() => {
    if (question === null) return;
    const timer = setTimeout(() => setSettled(question), MOMENT_MS);
    return () => clearTimeout(timer);
  }, [question]);
  return question !== null && settled === question;
}
