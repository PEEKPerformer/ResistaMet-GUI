// van der Pauw, ASTM F76 Method A: four wirings, moved by hand, one sheet
// resistance.
//
// The run asks for each wiring and waits for as long as the leads take. This
// view draws what to move, takes the answer, and shows each reading while the
// leads are still at hand. What is asked, what a reading is worth and what
// comes of the four is the backend's (session/vdp_run.py).

import { useState, type ReactNode } from "react";
import { useOutput } from "../../app/useOutput";
import { AskedStrip, drawnOutput, Drawing, TodaysSamples } from "../../frame";
import { circuitReport } from "../../instrument/circuit/report";
import { VdpWiring, type VdpWiringProps } from "../../instrument/circuit/VdpWiring";
import type { ReportedState } from "../../generated/events";
import type { HazardPreview } from "../../generated/settings";
import { silenced } from "../../lib/continuous/startNote";
import { fileName } from "../../lib/format";
import { leadVoltage, touchThreshold } from "../../lib/outputState";
import { isOwnLimit } from "../../lib/reading";
import { ABORT, askedWords, keptWords, retake } from "../../lib/vdpAsk";
import { useRunFacts } from "../../state/runFacts";
import { originOf } from "../../state/samples";
import { useCables } from "../../state/cables";
import { runPanelSettings, useSession } from "../../state/session";
import { useUi } from "../../state/ui";
import { inForce, leadsOn } from "../../state/vdp";
import { Dialog, Key, Notice } from "../../ui";
import { RunReport } from "../shared/RunReport";
import { Stage } from "../shared/Stage";
import { TerminalsSwitch, useOutputAt } from "../shared/TerminalsSwitch";
import { useNextSample } from "../shared/useNextSample";
import { useRun, type Run } from "../shared/useRun";
import { useTodaysSamples } from "../shared/useTodaysSamples";
import { CableColours } from "./CableColours";
import { Finished, Groups } from "./Finished";
import { useVdpRun, useWiringSteps } from "./useVdpRun";
import { Answers, askedFor, plainVolts, SettingsOfNext } from "./VdpStrips";
import { ohms, Voltages } from "./Voltages";
import styles from "./vdp.module.css";

const MODE = "vdp";

export function VdpView() {
  const run = useRun(MODE);
  return run.running ? <Going run={run} /> : <Idle run={run} />;
}

/** No run of this mode is going: the first wiring, or the last run's end. */
function Idle({ run }: { run: Run }) {
  const { lastRunEnded } = useSession();
  const { sampleName } = useUi();
  const { vdp } = useVdpRun(run);
  const steps = useWiringSteps();
  const today = useTodaysSamples(MODE);
  // Cancelled at the touch-safety question: there is nothing to tell.
  const ended = run.own && lastRunEnded?.reason !== "cancelled" ? lastRunEnded : null;
  const measured = ended !== null && ended.ok && vdp.result !== null && vdp.result.valid !== false;
  const after = useNextSample(today);
  // With nothing of a run to show, what the next one begins with.
  const first = ended === null || vdp.readings.length === 0;
  const { overrides, resolved } = run;
  const at = useOutputAt(run);
  // Said whatever is on the display: with the question silenced, only here.
  const high = highVoltage(resolved?.hazard ?? null);
  return (
    <Stage
      done={measured}
      pane={
        <>
          <TodaysSamples title="van der Pauw" {...today} current={measured ? today.current : undefined} />
          {measured ? <Groups result={vdp.result!} /> : null}
        </>
      }
      strip={<SettingsOfNext run={run} after={after} note={[at, first || high === null ? null : `${high.title}. ${high.asks}`].filter(Boolean).join(" ") || undefined} />}
    >
      {run.commands.error ? <Notice tone="alarm" title={run.commands.error} /> : null}
      {first && high !== null ? (
        <div className={styles.above}>
          <Notice tone="attention" title={high.title}>
            {high.asks}
          </Notice>
        </div>
      ) : null}
      {ended !== null && steps !== null ? <Finished vdp={vdp} steps={steps} ended={ended} sample={originOf(vdp.runId).sample ?? "the sample"} /> : null}
      {first ? <TerminalsSwitch run={run} /> : null}
      {first ? (
        <Wiring
          current={0}
          sample={sampleName.trim() || "sample"}
          words={{ step: "First wiring", note: beforeStart(overrides, resolved?.derived.vdp_wiring_s), preview: true }}
          output="off"
        />
      ) : null}
    </Stage>
  );
}

/** What Start will do, and what it takes of the person at the bench. */
function beforeStart(settings: Record<string, unknown>, wiringS: unknown): string {
  const time = typeof wiringS === "number" ? `, about ${roughly(wiringS)} to measure each` : "";
  return sentences(askedFor(settings).join(", "), `Four wirings by hand${time}`, "Connect when asked, with the output off");
}

/** The settings of a run this window did not see start are not known. */
const sentences = (...said: (string | false)[]): string => said.flatMap((text) => (text ? [`${text}.`] : [])).join(" ");

function roughly(seconds: number): string {
  if (seconds >= 100) return `${Math.round(seconds / 60)} min`;
  return seconds < 1.5 ? "1 s" : `${Math.round(seconds)} s`;
}

function highVoltage(hazard: HazardPreview | null): { title: string; asks: string } | null {
  if (!hazard?.hazardous || hazard.voltage_v === null) return null;
  return {
    title: `Up to ${plainVolts(hazard.voltage_v)} on the leads you move`,
    asks: hazard.will_prompt ? "Start asks before the output turns on." : silenced(hazard),
  };
}

function Going({ run }: { run: Run }) {
  const session = useSession();
  const { output } = useOutput();
  const { vdp, ask, open, answer } = useVdpRun(run);
  const steps = useWiringSteps();
  const [aborting, setAborting] = useState<string | null>(null);

  const { readings, measuring } = vdp;
  const measurement = runPanelSettings(session, MODE);
  const readingAt = inForce(readings);
  const measured = readingAt.flatMap((reading, i) => (reading ? [i] : []));
  const at = ask?.index ?? measuring ?? readings.at(-1)?.index ?? 0;
  const begun = ask !== null || measuring !== null || readings.length > 0;
  const from = leadsOn(vdp);
  const { report } = useRunFacts(vdp.runId);
  const volts = leadVoltage(MODE, measurement);
  const sample = originOf(vdp.runId).sample ?? "sample";

  const abort = () => (measured.length > 0 ? setAborting(ask!.promptId) : answer(ABORT));
  // Nobody waits for an agent's run for ever; the backend gives it up.
  const patient = session.runStartedBy !== "agent";
  const asked = askedFor(measurement);
  const strip = ask ? (
    <Answers
      ask={ask}
      open={open}
      reading={ohms(readingAt[ask.index] ?? null)}
      note={sentences(asked.join(", "), patient && "No time limit")}
      onAnswer={answer}
      onAbort={abort}
    />
  ) : (
    <AskedStrip asked={asked} file={fileName(session.status?.path)} />
  );
  const pane = (
    <>
      <header className={styles.title}>
        <h1>van der Pauw</h1>
        <span>{begun ? `wiring ${at + 1} of 4` : "connecting"}</span>
      </header>
      {steps ? <Voltages steps={steps} readings={readings} now={begun ? at : null} /> : null}
      {begun ? <RunReport mode={MODE} settings={measurement ?? {}} flag={readings.at(-1)?.flag ?? null} /> : null}
      <CableColours />
    </>
  );
  return (
    <Stage pane={pane} strip={strip} ownsPrompt="vdp_geometry">
      {run.commands.error ? <Notice tone="alarm" title={run.commands.error} /> : null}
      <Wiring
        reported={report}
        current={at}
        connected={measuring === null ? from : measuring}
        readings={readings}
        sample={sample}
        words={ask ? askedWords(ask, from) : begun ? null : { step: "First wiring", note: "Connecting to the instrument.", preview: true }}
        output={begun ? drawnOutput(output) : "off"}
        hazard={volts !== null && volts >= touchThreshold(measurement) ? plainVolts(volts) : null}
        onRetake={open ? (i) => answer(retake(i)) : undefined}
      />
      {aborting !== null && aborting === ask?.promptId ? (
        <Dialog
          title="Abort this run?"
          actions={
            <>
              <Key onClick={() => setAborting(null)}>Go on</Key>
              <Key onClick={() => answer(ABORT)}>Abort</Key>
            </>
          }
        >
          <p>{keptWords(measured, true)}</p>
        </Dialog>
      ) : null}
    </Stage>
  );
}

interface WiringProps extends Pick<VdpWiringProps, "current" | "sample" | "hazard" | "onRetake"> {
  /** What the instrument said of itself with its last reading. */
  reported?: ReportedState | null;
  connected?: number | null;
  readings?: Parameters<typeof inForce>[0];
  words: VdpWiringProps["words"];
  output: "on" | "off" | "unknown";
}

function Wiring({ reported = null, connected = null, readings = [], output, words, ...rest }: WiringProps): ReactNode {
  const steps = useWiringSteps();
  const cables = useCables();
  if (steps === null) return null;
  const at = inForce(readings);
  const last = readings.at(-1);
  return (
    <Drawing
      draw={(size) => (
        <VdpWiring
          {...size}
          {...rest}
          steps={steps}
          connected={connected}
          report={circuitReport(output, reported, isOwnLimit(last?.flag ?? "OK"))}
          resistances={at.map(ohms)}
          doubtful={at.flatMap((reading, i) => (reading?.problem ? [i] : []))}
          cables={cables}
          words={words ?? null}
        />
      )}
    />
  );
}
