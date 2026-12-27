// Whether a keydown is the operator pressing a one-letter shortcut: M to mark
// the moment, L to label the mark.
//
// Not while typing in a field, not as part of another shortcut (Cmd+M
// minimises the window on macOS), and once per press: a held key repeats, and
// each repeat would write another mark into the data.

export interface KeyPress {
  key: string;
  metaKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  repeat: boolean;
  /** tagName of the event target, if it is an element. */
  targetTag: string | null;
}

export function isLetterKey(press: KeyPress, letter: string): boolean {
  if (press.key.toLowerCase() !== letter) return false;
  if (press.metaKey || press.ctrlKey || press.altKey || press.repeat) return false;
  return !(press.targetTag !== null && /^(INPUT|TEXTAREA|SELECT)$/.test(press.targetTag));
}
