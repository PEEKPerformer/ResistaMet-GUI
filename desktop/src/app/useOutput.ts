// The instrument's output as this window knows it, for the lamp and for the
// edge of the display (lib/outputState.ts).

import type { Output } from "../frame";
import { askFor, readingFrom } from "../instrument/plane/fromBackend";
import type { Ask } from "../instrument/plane/operating";
import { limitText } from "../instrument/plane/planeWords";
import { contactOf } from "../lib/contact";
import { outputOf } from "../lib/outputState";
import { runGoing } from "../lib/runState";
import { runPanelSettings, useSession } from "../state/session";
import { useMeasuringLeads } from "../state/cableNull";
import { useInstrumentAsk } from "../state/instrumentAsk";
import { useLatestSample, type LatestSample } from "../state/samples";
import { useShell } from "./shell";
import { useNow } from "./useNow";

export interface OutputNow {
  output: Output;
  /** What the run going asks of the instrument, and its last reading. */
  ask: Ask | null;
  latest: LatestSample | null;
  measurement: Record<string, unknown> | null;
}

export function useOutput(): OutputNow {
  const session = useSession();
  const { address } = useShell();
  const sample = useLatestSample();
  const { asking } = useInstrumentAsk();
  const measuringLeads = useMeasuringLeads();
  const { status, runs, gap, connectedRun, energizedRun, seenOffAt, outputOffAt, outputUnasked, instrument } = session;
  const going = runGoing(status);
  const lost = contactOf(session) === "lost";
  const now = useNow(going && (lost || status!.state === "stopping"));

  const mode = going ? status!.mode : null;
  const latest = going && sample !== null && sample.mode === mode ? sample : null;
  const measurement = mode === null ? null : runPanelSettings(session, mode);
  const ask = mode === null || measurement === null ? null : askFor(mode, measurement);
  const volts = latest?.values.voltage;
  const at = typeof measurement?.gpib_address === "string" ? measurement.gpib_address : address;
  const file = runs.going?.path ?? status?.path ?? null;
  // A van der Pauw run has its file before it first asks for a wiring, with the
  // output still off. A window that has seen it connect, and has missed nothing
  // since, sees it turn the output on too.
  const seenFromTheStart = mode === "vdp" && connectedRun === status?.run_id && contactOf(session) === "live" && !gap;
  // What one instrument said is not said of another, at the address set since.
  const here = at === null || instrument === null || instrument.address === at;
  const output = outputOf({
    status,
    lost,
    // A page that was reloaded has not seen the run turn it on.
    energized: going && (energizedRun === status!.run_id || latest !== null || (file !== null && !seenFromTheStart)),
    measurement,
    limit: ask && limitText(ask),
    reading: latest && { volts: typeof volts === "number" && Number.isFinite(volts) ? volts : null, below: readingFrom(latest)?.below, at: latest.receivedAt },
    inDoubt: (status?.output_may_be_on ?? []).length > 0,
    seenOffAt,
    offAt: here ? outputOffAt : null,
    unasked: here && outputUnasked,
    asking,
    nulling: measuringLeads || status?.state === "nulling" || status?.state === "self_testing",
    address: at,
    now,
  });
  return { output, ask, latest, measurement };
}
