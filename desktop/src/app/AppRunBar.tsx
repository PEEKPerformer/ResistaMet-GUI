// The run bar, wired to the session: what the output is doing, what is being
// measured, and the run's commands. It is outside the views so that no view,
// busy, broken or not open, can be in the way of Stop.

import { RunBar, type Draw, type Fact } from "../frame";
import { Plane } from "../instrument/plane/Plane";
import { readingFrom } from "../instrument/plane/fromBackend";
import { contactOf } from "../lib/contact";
import { MODE_LABEL } from "../lib/fields";
import { formatElapsed } from "../lib/format";
import { touchThreshold } from "../lib/outputState";
import { isContinuous, runGoing } from "../lib/runState";
import { getSeries } from "../state/samples";
import { useSession, type SessionSnapshot } from "../state/session";
import { useUi } from "../state/ui";
import { VIEWS } from "../views/registry";
import { useApi } from "./AppContext";
import { useMarking } from "./MarkLabel";
import { useNow } from "./useNow";
import { useOutput } from "./useOutput";
import type { RunCommands } from "./useRunCommands";
import type { Stop } from "./useStop";

export function AppRunBar({ stop, commands }: { stop: Stop; commands: RunCommands }) {
  const api = useApi();
  const session = useSession();
  const ui = useUi();
  const { output, ask, latest, measurement } = useOutput();
  const { status, instrument } = session;
  const going = runGoing(status);
  const lost = contactOf(session) === "lost";
  const now = useNow(going);
  const waiting = status?.state === "awaiting_prompt";
  const reads = going && !waiting && status!.mode !== null && isContinuous(status!.mode);
  const paused = status?.state === "paused";
  const { mark, field } = useMarking(reads && !lost, (label) => void commands.send("mark", () => api.mark(label)));

  const reading = latest && readingFrom(latest);
  const drawLamp: Draw = (size) => (
    <Plane
      face="lamp"
      {...size}
      limits={instrument}
      ask={ask}
      reported={{ source: reading !== null, limit: false }}
      output={output.state}
      reading={reading}
      hazardV={touchThreshold(measurement)}
    />
  );
  const view = VIEWS.find(({ id }) => id === ui.view);
  return (
    <RunBar
      output={output}
      drawLamp={drawLamp}
      facts={going ? runFacts(session, elapsed(latest?.elapsedS ?? null, now)) : idleFacts(view?.label ?? "", session)}
      running={going || (output.state === "unknown" && output.mayBeOn)}
      stopping={stop.asked || status?.state === "stopping"}
      onStop={stop.send}
      pause={
        reads
          ? { paused, onToggle: () => void (paused ? commands.send("resume", () => api.resume()) : commands.send("pause", () => api.pause())) }
          : undefined
      }
      onMark={reads ? mark : undefined}
      outOfReach={lost}
    >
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

function runFacts({ status, runs, runStartedBy }: SessionSnapshot, time: string | null): Fact[] {
  const { mode } = status!;
  const waiting = status!.state === "awaiting_prompt";
  return [
    ...(runStartedBy === "agent" ? [{ label: "Started by", value: "AI agent", plate: true }] : []),
    { label: waiting ? "Waiting for an answer" : mode === null ? "Run" : MODE_LABEL[mode], value: runs.going?.sample ?? "unnamed" },
    ...(runs.going?.user ? [{ label: "Operator", value: runs.going.user, minor: true }] : []),
    ...(time === null || waiting ? [] : [{ label: "Elapsed", value: time }]),
  ];
}

function idleFacts(view: string, { instrument }: SessionSnapshot): Fact[] {
  const known = instrument === null ? [] : [{ label: "Instrument", value: instrument.model === null ? "Unknown model" : `Keithley ${instrument.model}`, minor: true }, { label: "Address", value: instrument.address, minor: true }];
  return [{ label: "Showing", value: view }, ...known];
}
