// Reads a run's CSV the way a person with a text editor would. Deliberately
// not src/lib/csv.ts: the file is checked independently of the app's reader.

export interface DataFile {
  /** The block above the data: what the run was. */
  header: Record<string, string>;
  /** The block below it, written when the run ends; empty if it never did. */
  footer: Record<string, string>;
  rows: Record<string, string>[];
}

const FOOTER = "# --- run completed ---";

function entries(lines: string[]): Record<string, string> {
  const pairs = lines.map((line) => /^# ([^:]+): (.*)$/.exec(line)).filter((match) => match !== null);
  return Object.fromEntries(pairs.map((match) => [match[1]!, match[2]!]));
}

/** A cell with a comma in it ("V_21,34") is quoted. */
function cells(line: string): string[] {
  return [...line.matchAll(/(?:^|,)(?:"([^"]*)"|([^,]*))/g)].map((match) => match[1] ?? match[2] ?? "");
}

export function parseDataFile(text: string): DataFile {
  const lines = text.split(/\r?\n/);
  const end = lines.indexOf(FOOTER);
  const body = end === -1 ? lines : lines.slice(0, end);
  const [columns, ...data] = body.filter((line) => line !== "" && !line.startsWith("#")).map(cells);
  return {
    header: entries(body),
    footer: end === -1 ? {} : entries(lines.slice(end + 1)),
    rows: data.map((row) => Object.fromEntries((columns ?? []).map((name, i) => [name, row[i] ?? ""]))),
  };
}
