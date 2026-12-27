// Ctrl+1 (Cmd+1) opens the first view of the rail, and so on, as in the
// PySide6 app.

export interface DigitPress {
  /** KeyboardEvent.code: the place of the key, whatever it types. */
  code: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  shiftKey: boolean;
}

/** The index of the view the keys ask for, or null. */
export function viewIndexForKey(press: DigitPress, views: number): number | null {
  if (press.ctrlKey === press.metaKey || press.altKey || press.shiftKey) return null;
  const digit = Number(/^(?:Digit|Numpad)([1-9])$/.exec(press.code)?.[1] ?? 0);
  return digit >= 1 && digit <= views ? digit - 1 : null;
}
