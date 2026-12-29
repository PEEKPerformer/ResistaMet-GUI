// Runs something at most once in an interval, and never loses the last call:
// what came in between is caught up with when the interval is over.

interface Paced {
  /** Now, if the interval allows it; otherwise as soon as it does. */
  call: () => void;
  /** Now, whatever ran before. */
  now: () => void;
  stop: () => void;
}

export function atMost(everyMs: number, run: () => void): Paced {
  let waiting: ReturnType<typeof setTimeout> | null = null;
  let last = Number.NEGATIVE_INFINITY;
  const stop = () => {
    if (waiting !== null) clearTimeout(waiting);
    waiting = null;
  };
  const now = () => {
    stop();
    last = Date.now();
    run();
  };
  const call = () => {
    if (waiting !== null) return;
    // Never longer than the interval: the computer's clock can be set back.
    const wait = Math.min(everyMs, last + everyMs - Date.now());
    if (wait <= 0) now();
    else waiting = setTimeout(now, wait);
  };
  return { call, now, stop };
}
