// How Rs comes from V and I, and what is wrong with every value of it. The
// method stands first and by itself, because one more setting can switch it.

import { cautions, correctionWords, differsWords } from "../../lib/map/correctionWords";
import { Notice, Reason } from "../../ui";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

export function CorrectionLine({ fp }: { fp: FourPoint }) {
  const { check, size, spots } = fp;
  if (check.answer === null) return <p className={styles.correction}>&nbsp;</p>;
  const words = correctionWords(check.answer, size);
  // What the last spot was measured with, when the next would not be.
  const last = spots.filter((spot) => spot.excluded == null).at(-1)?.settings?.method;
  const was = last == null || last === check.answer.correction.method ? null : last === "f84" ? "F84" : "K";
  return (
    <p className={styles.correction} data-stale={!check.current}>
      <b className={styles.method}>{words.method}</b>
      {was ? <strong>Switched from {was}. </strong> : null}
      <b>{words.formula}</b>{words.because ? `, ${words.because}` : null}. <span data-missing={words.rho.includes("needs")}>{words.rho}</span>.
    </p>
  );
}

/** What puts every value of this film off, with what would mend it. */
export function Cautions({ fp }: { fp: FourPoint }) {
  const skipped = fp.map?.skipped ?? [];
  const differ = differsWords(fp.map?.differs ?? []);
  const found = fp.check.answer === null ? [] : cautions(fp.check.answer, fp.size);
  return (
    <>
      {found.map(({ title, text }) => (
        <Notice key={title} tone="attention" title={title}>
          {text}
        </Notice>
      ))}
      {skipped.length > 0 ? (
        <Reason>
          {skipped.length} {skipped.length === 1 ? "run" : "runs"} not counted: {skipped.map(({ file, reason }) => `${file}, ${reason}`).join("; ")}.
        </Reason>
      ) : null}
      {differ ? (
        <Notice tone="attention" title={differ}>
          Their spread is not only the film’s.
        </Notice>
      ) : null}
      {fp.map?.edits_unread ? (
        <Notice tone="alarm" title="Every spot is counted: what was left out could not be read.">
          {fp.map.edits_unread}
        </Notice>
      ) : null}
    </>
  );
}
