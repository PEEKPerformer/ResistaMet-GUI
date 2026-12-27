// Reading a ResistaMet CSV back: the #-prefixed metadata header, the column
// row, the numeric rows, and the #-prefixed block a finished run appends.
// Enough for a preview, not a general CSV parser.

export interface ParsedCsv {
  metadata: Record<string, string>;
  /** What the run wrote after its rows: when and why it ended, four-point
   *  spot statistics, the van der Pauw result. Empty for a run that was cut
   *  off before it could finish the file. */
  footer: Record<string, string>;
  columns: string[];
  /** Column -> numeric values (NaN where the cell was not a number). */
  data: Record<string, number[]>;
  /** Non-numeric columns (compliance, event) kept as text. */
  text: Record<string, string[]>;
  rows: number;
}

export function parseResistametCsv(source: string): ParsedCsv {
  const metadata: Record<string, string> = {};
  const footer: Record<string, string> = {};
  const lines = source.split(/\r?\n/);
  const old = lines[0] === OLD_BLOCK;
  let i = 0;
  for (; i < lines.length; i++) {
    const line = lines[i] ?? "";
    if (!line.startsWith("#")) break;
    readMetadataLine(line, metadata, old);
  }
  while (i < lines.length && (lines[i] ?? "").trim() === "") i++;
  const columns = splitRow(lines[i] ?? "");
  i++;

  const data: Record<string, number[]> = {};
  const text: Record<string, string[]> = {};
  const numericColumn = columns.map(() => true);
  const hasValue = columns.map(() => false);
  const cells: string[][] = [];
  for (; i < lines.length; i++) {
    const line = lines[i] ?? "";
    if (line.trim() === "") continue;
    if (line.startsWith("#")) {
      readMetadataLine(line, footer, old);
      continue;
    }
    const row = splitRow(line);
    cells.push(row);
    row.forEach((cell, c) => {
      if (cell === "") return;
      hasValue[c] = true;
      if (numericColumn[c] && cellNumber(cell) === null) numericColumn[c] = false;
    });
  }
  columns.forEach((name, c) => {
    // A column with no value at all (no event was marked) is not a quantity.
    if (numericColumn[c] && hasValue[c]) data[name] = cells.map((row) => cellNumber(row[c] ?? "") ?? NaN);
    else text[name] = cells.map((row) => row[c] ?? "");
  });
  return { metadata, footer, columns, data, text, rows: cells.length };
}

/** A cell as a number, or null when it is text. The backend writes Python's
 *  "nan" and "inf" for a quantity it could not compute, such as conductivity
 *  with no thickness given; those are numbers, and one of them must not turn
 *  the whole column into text. */
function cellNumber(cell: string): number | null {
  const special = /^([-+]?)(nan|inf|infinity)$/i.exec(cell);
  if (special) return special[2]!.toLowerCase() === "nan" ? NaN : special[1] === "-" ? -Infinity : Infinity;
  const value = Number(cell);
  return cell === "" || Number.isNaN(value) ? null : value;
}

/** Opens a metadata block as v1 wrote it until December 2025. */
const OLD_BLOCK = "### METADATA START ###";

/** "# key: value" into `into`, or "# key,value" from an old file. A line
 *  without a key, such as the marker that opens the end block, carries
 *  nothing. */
function readMetadataLine(line: string, into: Record<string, string>, old: boolean): void {
  const body = line.slice(1).trim();
  const at = body.indexOf(old ? "," : ":");
  if (at <= 0) return;
  into[body.slice(0, at).trim()] = old ? (splitRow(body.slice(at + 1))[0] ?? "") : body.slice(at + 1).trim();
}

function splitRow(line: string): string[] {
  // Fields are never quoted in these files except the event label, which may
  // hold a semicolon-joined list; a minimal quote-aware split covers it.
  const out: string[] = [];
  let current = "";
  let quoted = false;
  for (const ch of line) {
    if (ch === '"') quoted = !quoted;
    else if (ch === "," && !quoted) {
      out.push(current);
      current = "";
    } else current += ch;
  }
  out.push(current);
  return out.map((s) => s.trim());
}

/** How a sweep file is drawn: current against voltage, one trace per leg. */
export interface SweepPreview {
  x: string;
  y: string;
  /** Row ranges, `to` exclusive: one for a one-way sweep, two for up-down. */
  legs: { from: number; to: number }[];
}

/** A sweep file's voltage and current columns: `V_source,I_meas` for a
 *  voltage sweep, `V_meas,I_source` for a current sweep. Files written before
 *  the names followed the source have `V_source,I_meas` for both, and only
 *  `params.source_function` says which was sourced. */
const SWEEP_COLUMNS = [
  { x: "V_source", y: "I_meas" },
  { x: "V_meas", y: "I_source" },
] as const;

/** The I-V axes of a sweep file, or null for any other file. A sweep file
 *  has no elapsed time; its rows are the sweep's points in order. */
export function sweepPreview(parsed: ParsedCsv): SweepPreview | null {
  const pair = SWEEP_COLUMNS.find(({ x, y }) => parsed.data[x] && parsed.data[y]);
  if (!pair) return null;
  const voltage = parsed.data[pair.x]!;
  const current = parsed.data[pair.y]!;
  const currentSourced = pair.y === "I_source" || parsed.metadata["params.source_function"] === "current";
  return { x: pair.x, y: pair.y, legs: sweepLegs(currentSourced ? current : voltage) };
}

/** Split a swept quantity where it turns round. The leg that comes back
 *  starts at the first point after the last step forward, so a turning value
 *  that is measured twice gives one point to each leg. */
export function sweepLegs(sourced: number[]): { from: number; to: number }[] {
  const legs: { from: number; to: number }[] = [];
  let from = 0;
  let heading = 0;
  let lastStep = 0; // index reached by the last step in the leg's direction
  for (let i = 1; i < sourced.length; i++) {
    const step = Math.sign(sourced[i]! - sourced[i - 1]!);
    if (step === 0 || Number.isNaN(step)) continue;
    if (heading !== 0 && step !== heading) {
      legs.push({ from, to: lastStep + 1 });
      from = lastStep + 1;
    }
    heading = step;
    lastStep = i;
  }
  if (sourced.length > 0) legs.push({ from, to: sourced.length });
  return legs;
}
