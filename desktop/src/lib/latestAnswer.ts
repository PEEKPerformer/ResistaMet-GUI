// A question to the backend that follows what the operator is changing: asked
// once the changes have rested, and answered only by the newest one. Replies
// can come back out of order, and an old one shown last describes settings
// that are no longer on screen.

/** Ask after `restMs`. Call the returned function when the question is out
 *  of date: it is not asked, or its answer goes nowhere. */
export function askAfterRest<T>(
  ask: () => Promise<T>,
  answered: (value: T) => void,
  failed: (reason: unknown) => void,
  restMs: number,
): () => void {
  let current = true;
  const timer = setTimeout(() => {
    ask().then(
      (value) => {
        if (current) answered(value);
      },
      (reason: unknown) => {
        if (current) failed(reason);
      },
    );
  }, restMs);
  return () => {
    current = false;
    clearTimeout(timer);
  };
}
