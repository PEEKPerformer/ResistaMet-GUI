// What a run was measured with, and its file's two blocks word for word.

import type { RunEntry } from "../../generated/results";
import type { ParsedCsv } from "../../lib/csv";
import { formatElapsed } from "../../lib/format";
import { numberIn, within, type Json } from "../../lib/results/stats";
import { counted, settingWords } from "../../lib/results/words";
import styles from "./results.module.css";

export function RunSettings({ run, summary }: { run: RunEntry; summary: Json | null }) {
  const meta = (within(summary, "metadata") ?? {}) as Json;
  const said = (key: string) => (meta[key] === undefined || meta[key] === null ? null : String(meta[key]));
  const departures = Object.keys(meta).filter((key) => /^test\.departures\..+\.used$/.test(key));
  const rows: [string, string | null][] = [
    ...run.settings.map((setting): [string, string] => [setting.name, settingWords(setting)]),
    ["Test", run.test ? `${run.test.name}${run.test.version === null ? "" : `, version ${run.test.version}`}` : null],
    ["Changed from the test", departures.length > 0 ? departures.map((key) => key.split(".")[2]).join(", ") : null],
    ["Instrument", said("instrument")],
    ["Address", said("gpib_address")],
    ["Measured with", said("software_version") && `ResistaMet ${said("software_version")}`],
    ["Started by", said("started_by") === "agent" ? "An agent" : null],
  ];
  const compliance = numberIn(summary, "compliance", "rows");
  const marks = (within(summary, "marks") ?? []) as { elapsed_s: number | null; label: string }[];
  const marked = numberIn(summary, "marks_total") ?? marks.length;
  return (
    <div className={styles.record}>
      <dl>
        {rows.map(([name, value]) =>
          value ? (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ) : null,
        )}
      </dl>
      {compliance ? <p className={styles.flagged}>{counted(compliance, "reading")} at the limit</p> : null}
      {marks.length > 0 ? (
        <>
          <h3>Marks</h3>
          <ol>
            {marks.map((mark, i) => (
              <li key={i}>
                <time>{mark.elapsed_s === null ? "" : formatElapsed(mark.elapsed_s)}</time> {mark.label}
              </li>
            ))}
          </ol>
          {marked > marks.length ? <p className={styles.quiet}>and {marked - marks.length} more in the file</p> : null}
        </>
      ) : null}
    </div>
  );
}

/** As the file has it, digit for digit. For a run too long to be shown the
 *  summary has the same lines, its numbers read and written again. */
export function FileHeader({ rows, summary }: { rows: ParsedCsv | null; summary: Json | null }) {
  if (rows === null && summary === null) return <p className={styles.quiet}>Not read.</p>;
  return (
    <div className={styles.record}>
      <h3>End of run</h3>
      <Block entries={rows?.footer ?? within(summary, "end")} none="None: the run did not finish this file." />
      <h3>Header</h3>
      <Block entries={rows?.metadata ?? within(summary, "metadata")} none="This file has none." />
    </div>
  );
}

function Block({ entries, none }: { entries: unknown; none: string }) {
  const found = Object.entries((entries ?? {}) as Json);
  if (found.length === 0) return <p className={styles.quiet}>{none}</p>;
  return (
    <table className={styles.block}>
      <tbody>
        {found.map(([key, value]) => (
          <tr key={key}>
            <th scope="row">{key}</th>
            <td>{value === null ? "" : Array.isArray(value) ? value.join(", ") : String(value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
