// The plane with logarithmic axes: large before a run, small beside one.

import { useMemo } from "react";
import { envelopeOf, type Envelope, type InstrumentLimits } from "./envelope.ts";
import { Ground } from "./Ground.tsx";
import { flagOf, landingOf } from "./landing.ts";
import { Asked, Dots, FlagMark, Labels, LastBox, Named, Needle, Notes } from "./layers.tsx";
import { Lens } from "./Lens.tsx";
import { lastReading, type Readings } from "./noiseLens.ts";
import { isReading, isReversal, operatingPoint, peakSource, type Ask, type Reading } from "./operating.ts";
import { boxesOf, frameOf, hazardBands, px, type Frame } from "./planeGeometry.ts";
import { planeDescription, type LastRun, type Output } from "./planeWords.ts";
import { Withheld, Words } from "./Words.tsx";
import styles from "./plane.module.css";

interface PlaneState {
  width: number;
  height: number;
  limits: InstrumentLimits | null;
  ask: Ask | null;
  /** What of the ask the instrument has confirmed, by status or read-back. */
  reported: { source: boolean; limit: boolean };
  output: Output;
  /** The latest reading of this run; null before one. */
  reading: Reading | null;
  /** The touch-safety threshold in volts; 0 when it is switched off. */
  hazardV: number;
}

export interface LargeProps extends PlaneState {
  /** The last run of this kind, to show where such a sample would sit. */
  last: LastRun | null;
}

export interface SmallProps extends PlaneState {
  /** The run's readings, newest last; the lens shows the end of them. */
  recent: Readings | null;
  /** The same at the reversed current, when every reading is a pair. */
  reversed?: Readings | null | undefined;
}

export const LargeFace = (props: LargeProps) => <LogFace {...props} recent={null} large />;
export const SmallFace = (props: SmallProps) => <LogFace {...props} last={null} large={false} />;

function LogFace(props: LargeProps & SmallProps & { large: boolean }) {
  const { width, height, reported, output, reading, hazardV, recent, reversed = null, large } = props;
  const limits = useContent(props.limits);
  const ask = useContent(props.ask);
  const last = useContent(props.last);
  const compact = !large && (width < 330 || height < 300);

  const plan = useMemo(() => {
    const known = envelopeOf(limits);
    const envelope = known ?? standIn(ask);
    const boxes = ask === null ? [] : boxesOf(ask, envelope);
    const area = {
      left: 8,
      top: large ? 34 : 32,
      right: width - (large ? Math.min(118, width * 0.13) : compact ? 72 : 84),
      bottom: height - 8,
    };
    // Nothing happens under zero amps when only positive levels are asked for.
    const upperHalf = large && boxes.every((box) => box.sign > 0);
    return { known, envelope, boxes, frame: frameOf(area, envelope, upperHalf ? 0.86 : 0.5, large ? 40 : 8) };
  }, [limits, ask, width, height, large, compact]);
  const { known, envelope, frame } = plan;

  // Auto-ohms picks its own current, and each reading says which.
  const answered = ask !== null && plan.boxes.length === 0 && reading !== null && Math.abs(reading.i) > 0;
  const shown: Ask | null = answered ? { ...ask, drive: { kind: "level", level: reading.i } } : ask;
  const boxes = answered ? boxesOf(shown!, envelope) : plan.boxes;
  const expected = reading === null && ask !== null && last !== null ? operatingPoint(ask, last.ohms) : null;
  // The other half of a reversed pair: as measured, or as it is expected.
  const met = reading ?? expected;
  const opposite =
    !isReversal(ask) || met === null ? null : ((reading && lastReading(reversed)) ?? { v: -met.v, i: -met.i });
  const landing = landingOf({ ask: shown, output, reading, last });
  const flag = landing === null ? null : flagOf(frame, envelope, landing, width);
  const confirmed = output !== "unknown";

  return (
    <div className={styles.plane} style={{ width, height }}>
      <Ground
        width={width}
        height={height}
        frame={frame}
        envelope={envelope}
        known={known !== null}
        hazardV={hazardV}
        compact={compact}
      />
      <svg
        className={styles.sheet}
        width={width}
        height={height}
        role="img"
        aria-label={planeDescription({ ask, reported, output, reading, envelope: known, hazardV })}
      >
        {last !== null && boxes[0] !== undefined && (
          <LastBox frame={frame} now={boxes[0]} then={boxesOf(last.ask, envelope)[0]} />
        )}
        {shown !== null && (
          <Asked
            frame={frame}
            envelope={envelope}
            ask={shown}
            boxes={boxes}
            sourceSure={confirmed && (reported.source || answered)}
            limitSure={confirmed && reported.limit && shown.limit !== null}
            live={output === "on"}
            hit={reading?.atLimit ?? expected?.atLimit ?? false}
            compact={compact}
          />
        )}
        {landing !== null && <Needle frame={frame} envelope={envelope} landing={landing} />}
        {recent !== null && reading !== null && (
          <Lens
            recent={recent}
            reversed={reversed}
            u={reading.uV && reading.uI ? { v: reading.uV, i: reading.uI } : null}
            from={
              isReading(reading.v) && isReading(reading.i) ? { x: frame.x(reading.v), y: frame.y(reading.i) } : null
            }
            place={lensPlace(frame, compact)}
            captioned={!compact}
          />
        )}
        <Labels
          frame={frame}
          envelope={envelope}
          width={width}
          height={height}
          large={large}
          hazardV={hazardV}
          avoid={flag?.room ?? null}
        />
        {shown !== null && boxes[0] !== undefined && !compact && <Named frame={frame} ask={shown} box={boxes[0]} />}
        {flag !== null && <FlagMark flag={flag} compact={compact} />}
        <Dots
          frame={frame}
          output={output}
          reading={reading}
          expected={expected}
          opposite={opposite}
          r={compact ? 5.5 : 8}
        />
        {large && <Notes frame={frame} height={height} envelope={known} />}
      </svg>
      {large && ask !== null && (
        <Words
          ask={ask}
          envelope={known}
          last={last}
          frame={frame}
          clearOf={hazardBands(frame, envelope, hazardV)[1]?.right ?? 0}
        />
      )}
      {!large && reading !== null && <Withheld reading={reading} frame={frame} />}
    </div>
  );
}

/** The same object for as long as its content is the same, whatever the caller
 *  builds per render: what is drawn from it is not worth redoing at 10 Hz. */
function useContent<T>(value: T): T {
  const key = JSON.stringify(value);
  return useMemo(() => JSON.parse(key) as T, [key]);
}

/** A range to draw on while the model is not known: the settings' own maxima
 *  of 200 V and 3 A with the usual 5 %, or the ask where it is larger. */
function standIn(ask: Ask | null): Envelope {
  const level = Math.abs((ask === null ? null : peakSource(ask)) ?? 0);
  const limit = Math.abs(ask?.limit ?? 0);
  const [v, i] = ask?.source === "voltage" ? [level, limit] : [limit, level];
  const corner = { v: Math.max(210, v), i: Math.max(3.15, i) };
  return { model: "", maxV: corner.v, maxI: corner.i, corners: [corner], powerBound: null };
}

function lensPlace(frame: Frame, compact: boolean): { x: number; y: number; r: number } {
  const [across, down] = [frame.right - frame.cx, frame.bottom - frame.cy];
  const r = px(Math.min(across * 0.38, down * 0.36));
  return { x: px(frame.cx + across * 0.48), y: px(frame.cy + down * (compact ? 0.56 : 0.53)), r };
}
