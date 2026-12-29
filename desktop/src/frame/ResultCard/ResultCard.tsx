// A finished run: the result, how it was spread, and the file it is in.

import type { ReactNode } from "react";
import type { Reading } from "../../lib/readout";
import { Key, Readout, Shortened, Stat, Stats, type ReadoutProps, type StatProps } from "../../ui";
import { Caption } from "../Display/Display";
import styles from "./ResultCard.module.css";

export interface ResultCardProps {
  /** "Resistance", and "mean of 1 260 readings, wafer A3". */
  title: string;
  note: string;
  reading: Reading;
  unit: string;
  stats: readonly StatProps[];
  file: { name: string; note: string };
  onOpenFolder?: (() => void) | undefined;
  onCopy?: (() => void) | undefined;
  /** The value is on the clipboard. */
  copied?: boolean | undefined;
  /** "small" beside a list; a screen of its own has the full size. */
  size?: ReadoutProps["size"];
  /** What qualifies the number: a Notice, a formula. */
  children?: ReactNode;
}

export function ResultCard({ title, note, reading, unit, stats, file, onOpenFolder, onCopy, copied, size, children }: ResultCardProps) {
  return (
    <section className={styles.card} aria-label="Result">
      <Caption title={title} note={note} />
      <Readout reading={reading} unit={unit} size={size} />
      <Stats>
        {stats.map((stat) => (
          <Stat key={stat.label} {...stat} />
        ))}
      </Stats>
      {children}
      <FileLine file={file} onOpenFolder={onOpenFolder} onCopy={onCopy} copied={copied} />
    </section>
  );
}

/** Where a result is kept, and what can be done with it. */
export function FileLine({ file, onOpenFolder, onCopy, copied = false }: Pick<ResultCardProps, "file" | "onOpenFolder" | "onCopy" | "copied">) {
  return (
    <div className={styles.file}>
      <div>
        <b>
          <Shortened ending={18}>{file.name}</Shortened>
        </b>
        <span>{file.note}</span>
      </div>
      {onOpenFolder ? (
        <Key size="small" onClick={onOpenFolder}>
          Open folder
        </Key>
      ) : null}
      {onCopy ? (
        <Key size="small" onClick={onCopy}>
          {copied ? "Copied" : "Copy value"}
        </Key>
      ) : null}
    </div>
  );
}
