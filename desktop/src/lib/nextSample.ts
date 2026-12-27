// The name to suggest for the next sample: people number them.

/** The name with its last number counted up, or "-2" added when it does not
 *  end in one. Names in `taken` are passed over. */
export function nextSample(name: string, taken: readonly string[] = []): string {
  const trimmed = name.trim();
  if (trimmed === "") return "";
  let next = trimmed;
  do next = countUp(next);
  while (taken.includes(next));
  return next;
}

function countUp(name: string): string {
  const number = /\d+$/.exec(name)?.[0];
  if (number === undefined) return /[-_ ]$/.test(name) ? `${name}2` : `${name}-2`;
  // BigInt: a barcode has more digits than a double.
  const up = String(BigInt(number) + 1n).padStart(number.length, "0");
  return name.slice(0, name.length - number.length) + up;
}
