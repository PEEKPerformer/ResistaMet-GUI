// Sending what stands in a field that is for one entry after another.

/** The field is empty at once: what is typed before the answer is the next
 *  entry. A refused one is there again, unless the next has been begun. */
export async function sendText(text: string, setText: (next: (now: string) => string) => void, send: () => Promise<unknown>): Promise<void> {
  setText(() => "");
  try {
    await send();
  } catch (reason) {
    setText((now) => (now === "" ? text : now));
    throw reason;
  }
}
