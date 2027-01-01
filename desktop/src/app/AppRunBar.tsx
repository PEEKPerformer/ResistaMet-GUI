// The run bar, wired to the session: what the output is doing, what is being
// measured, and the run's commands. It is outside the views so that no view,
// busy, broken or not open, can be in the way of Stop.

import type { SelfTestState } from "../generated/self_test";
import { useState } from "react";
import { drawnOutput, RunBar, type Draw, type Fact } from "../frame";
import { Plane } from "../instrument/plane/Plane";
import { readingFrom } from "../instrument/plane/fromBackend";
import { contactOf } from "../lib/contact";
import { lastCheck } from "../lib/checkLog";
import { ApiError } from "../lib/apiError";
import { clockTime, formatElapsed } from "../lib/format";
import { touchThreshold } from "../lib/outputState";
import { isContinuous, readingEnds, readingName, runGoing } from "../lib/runState";
import { runTitle } from "../lib/runTitle";
import { useRunFacts } from "../state/runFacts";
import { askInstrument, useInstrumentAsk, type InstrumentAsk } from "../state/instrumentAsk";
import { getSeries } from "../state/samples";
import { useSession, type SessionSnapshot } from "../state/session";
import { useSelfTest } from "../state/selfTest";
import { showPlace } from "../state/settingsPlace";
import { useTests, type TestsState } from "../state/tests";
import { setView } from "../state/ui";
import { Key } from "../ui";
import { useApi } from "./AppContext";
import { useMarking } from "./MarkLabel";
import { useShell } from "./shell";
import { useNow } from "./useNow";
import { useOutput } from "./useOutput";
import type { RunCommands } from "./useRunCommands";
import type { Stop } from "./useStop";

export function AppRunBar({ stop, commands }: { stop: Stop; commands: RunCommands }) {
  const api = useApi();
  const session = useSession();
  const { output, ask, latest, measurement } = useOutput();
  const { status, instrument } = session;
  const { checks } = useTests();
  const { address } = useShell();
  const { failed, oddity } = useInstrumentAsk();
  // Of the address in the lamp, and until something has answered there.
  const silent = (output.state === "unconnected" && !output.connecting) || (output.state === "off" && failed !== null && failed.at > (session.outputOffAt ?? 0));
  const unanswered = silent && failed?.address === address ? failed : null;
  const strange = output.state === "unknown" && oddity !== null;
  const toInstrument = () => {
    showPlace("instrument");
    setView("settings");
  };
  const going = runGoing(status);
  // Stop is never off, so it says so when there was nothing to stop.
  const nothing = stop.idle === null || going ? null : stop.idle === "asking" ? "Nothing is running. Asking the instrument." : output.state === "elsewhere" ? "Nothing is running here." : "Nothing is running.";
  // Beside "Not connected" the one seen before is not there, or at another address.
  const seen = output.state === "unconnected" ? [] : idleFacts(session, checks).filter(({ minor }) => !minor || nothing === null);
  const lost = contactOf(session) === "lost";
  const now = useNow(going);
  const waiting = status?.state === "awaiting_prompt";
  const reads = going && !waiting && status!.mode !== null && isContinuous(status!.mode);
  const paused = status?.state === "paused";
  // The letters are for a run of this window's, or one the person has turned
  // to: another begins while something else is being typed.
  const [reached, setReached] = useState<string | null>(null);
  const mine = status !== null && status.run_id !== null && (status.run_id === session.lastStart?.runId || status.run_id === reached);
  const { mark, field } = useMarking(reads && !lost, mine, (label) => void commands.send("mark", () => api.mark(label)));

  const selfTest = useSelfTest();
  const testing = status?.state === "self_testing";
  const { report } = useRunFacts(going ? status!.run_id : null);
  const reading = latest && readingFrom(latest);
  const drawLamp: Draw = (size) => (
    <Plane
      face="lamp"
      {...size}
      limits={instrument}
      ask={ask}
      // Nothing reads the limit back: the status word does not carry it.
      reported={{ source: report !== null && !lost && report.source === ask?.source, limit: false }}
      output={drawnOutput(output)}
      reading={reading}
      hazardV={touchThreshold(measurement)}
    />
  );
  return (
    <RunBar
      output={output}
      drawLamp={drawLamp}
      onConnect={() => (address === null ? toInstrument() : void askInstrument(api, address))}
      facts={going ? runFacts(session, elapsed(latest?.elapsedS ?? null, now), now) : testing ? testFacts(selfTest) : unanswered ? [noAnswer(unanswered)] : seen}
      running={going || testing || (output.state === "unknown" && output.mayBeOn)}
      stopping={stop.asked || status?.state === "stopping"}
      stopFailed={stop.error ?? undefined}
      onStop={stop.send}
      pause={
        // The backend's word: a run that has not begun to read would not keep a pause.
        going && status!.can_pause
          ? { paused, onToggle: () => void (paused ? commands.send("resume", () => api.resume()) : commands.send("pause", () => api.pause())) }
          : undefined
      }
      onMark={reads ? mark : undefined}
      outOfReach={lost}
      onReach={() => setReached(status?.run_id ?? null)}
    >
      <p role="status">{nothing}</p>
      {unanswered || strange ? <Key onClick={toInstrument}>What to check</Key> : null}
      {field}
    </RunBar>
  );
}

/** Seconds into the run: the file's own time where it has readings. */
function elapsed(latestS: number | null, now: number): string | null {
  if (latestS !== null) return formatElapsed(latestS);
  const { startedAt } = getSeries().origin;
  return startedAt === null ? null : formatElapsed((now - startedAt.getTime()) / 1000);
}

function runFacts({ status, runs, runStartedBy }: SessionSnapshot, time: string | null, now: number): Fact[] {
  const waiting = status!.state === "awaiting_prompt";
  const ends = status!.state === "stopping" ? readingEnds(status, now) : null;
  return [
    ...(ends ? [{ label: `This ${readingName(status!.mode)} cannot be interrupted`, value: `Output off ${ends}`, plate: true }] : []),
    ...(runStartedBy === "agent" ? [{ label: "Started by", value: "AI agent", plate: true }] : []),
    { label: waiting ? "Waiting for an answer" : runTitle(status!), value: runs.going?.sample ?? "unnamed", name: true },
    ...(time === null || waiting ? [] : [{ label: "Elapsed", value: time }]),
  ];
}

const testFacts = (state: SelfTestState | null): Fact[] => [{ label: "Self-test", value: state?.running && state.of > 0 ? `${state.done} of ${state.of}` : "starting" }];

/** The address is in the lamp beside it: said again, it left no room for what
 *  is wrong. */
function noAnswer({ address, reason, at }: NonNullable<InstrumentAsk["failed"]>): Fact {
  const title = reason instanceof ApiError ? reason.diagnosis?.title : undefined;
  return { label: `Asked ${clockTime(at)}`, value: title?.replace(` at ${address}`, "") ?? "No answer", name: true };
}

/** The instrument as last seen. */
function idleFacts({ instrument }: SessionSnapshot, checks: TestsState["checks"]): Fact[] {
  if (instrument === null) return [];
  const checked = lastCheck(checks, instrument.idn);
  return [
    { label: "Instrument", value: instrument.model === null ? "unknown model" : `Keithley ${instrument.model}` },
    { label: "Address", value: instrument.address, minor: true },
    ...(checked ? [{ label: `Checked ${checked.on}`, value: checked.how, minor: true }] : []),
  ];
}
