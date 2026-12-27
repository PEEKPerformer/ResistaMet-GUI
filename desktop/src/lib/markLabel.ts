// A mark is sent the moment M is pressed, so that it lands on the reading of
// that moment. What it was for can be typed at leisure and is written as a
// second mark, on a later row, that names the time of the first.

/** The backend's limit on a mark (routes_session.MarkRequest). */
export const MAX_MARK_LENGTH = 80;

/** What leaves room for the reference in a run of up to a week. */
export const MAX_TYPED_LENGTH = MAX_MARK_LENGTH - " (mark at 604800.000 s)".length;

/** `rowS`: the elapsed time of the row that carries the mark, as the file has
 *  it; null while it has not been written. Null for an empty label. */
export function markLabel(typed: string, rowS: number | null): string | null {
  // One line in a file: control characters and line separators become spaces.
  const text = typed.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, " ").split(/\s+/).filter(Boolean).join(" ");
  if (text === "") return null;
  const reference = rowS === null ? "" : ` (mark at ${rowS.toFixed(3)} s)`;
  return text.slice(0, MAX_MARK_LENGTH - reference.length).trimEnd() + reference;
}
