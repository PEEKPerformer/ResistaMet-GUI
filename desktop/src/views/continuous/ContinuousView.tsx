// The view for the four continuous modes: resistance, voltage source, current
// source and four-point probe. One component, parameterised by mode, because
// they share everything but which quantities are sourced and shown.
//
// Layout: controls across the top, live readout, the plot filling the rest,
// and the settings panel on the right. Settings are the operator's tab values
// on top of the profile; the backend resolves them (with issues and the
// hazard check) as they change, so Start is only offered for a run the backend
// will accept.

import { useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { Mode } from "../../generated/settings";
import { MODE_LABEL } from "../../lib/fields";
import type { Blocker } from "../../lib/startBlockers";
import { contactOf } from "../../lib/contact";
import { formatEngineering } from "../../lib/format";
import { selectedSourceCurrent, useSession } from "../../state/session";
import { useLatestSample } from "../../state/samples";
import { useUi } from "../../state/ui";
import { mapUnread, prepareSpot } from "../../state/spotMap";
import { activeMapId, useSpots } from "../../state/spots";
import { Badge, Button, Notice, Panel } from "../../components/ui";
import { AgentRunNotice } from "../../components/AgentRunNotice";
import { Icons } from "../../components/icons";
import { LivePlot } from "../../components/plot/LivePlot";
import { isMarkKey } from "../../lib/markKey";
import { FourPointPanel } from "./FourPointPanel";
import { describeClearance, preflightFor, useMapSync } from "./fourPointSpot";
import { MapPanel } from "./MapPanel";
import { HazardNotice } from "../shared/HazardNotice";
import { Warnings } from "../shared/Warnings";
import { SettingsPanel } from "../shared/SettingsPanel";
import { StartBlockers } from "../shared/StartBlockers";
import { useRun } from "../shared/useRun";
import { RunOutcome } from "../shared/RunOutcome";
import { RunStateBadge } from "../shared/RunStateBadge";
import styles from "../shared/runView.module.css";
import own from "./ContinuousView.module.css";

export type ContinuousMode = Exclude<Mode, "sweep" | "vdp">;

interface ReadoutSpec {
  key: string;
  label: string;
  unit: string;
  primary?: boolean;
  color: string;
}

const READOUTS: Record<ContinuousMode, ReadoutSpec[]> = {
  resistance: [
    { key: "resistance", label: "R", unit: "Ω", primary: true, color: "var(--data-r)" },
    { key: "voltage", label: "V", unit: "V", color: "var(--data-v)" },
    { key: "current", label: "I", unit: "A", color: "var(--data-i)" },
  ],
  source_v: [
    { key: "current", label: "I", unit: "A", primary: true, color: "var(--data-i)" },
    { key: "voltage", label: "V", unit: "V", color: "var(--data-v)" },
  ],
  source_i: [
    { key: "voltage", label: "V", unit: "V", primary: true, color: "var(--data-v)" },
    { key: "current", label: "I", unit: "A", color: "var(--data-i)" },
  ],
  four_point: [
    { key: "voltage", label: "V", unit: "V", primary: true, color: "var(--data-v)" },
    { key: "current", label: "I", unit: "A", color: "var(--data-i)" },
  ],
};

const WINDOWS: { label: string; seconds: number }[] = [
  { label: "30 s", seconds: 30 },
  { label: "5 min", seconds: 300 },
  { label: "1 h", seconds: 3600 },
  { label: "All", seconds: 0 },
];

export function ContinuousView({ mode }: { mode: ContinuousMode }) {
  const api = useApi();
  const session = useSession();
  const ui = useUi();
  const run = useRun(mode);
  const { overrides, resolved, locked, running: thisModeRunning } = run;
  const { waiting, error, send } = run.commands;
  const spots = useSpots();
  const { warning: spotWarning, pending: pendingSpot, mapError } = spots;
  const [windowS, setWindowS] = useState(300);

  // Four-point runs belong to a map of one operator on one sample name.
  const owner = useMemo(
    () => (mode === "four_point" && ui.username ? { user: ui.username, sample: ui.sampleName } : null),
    [mode, ui.username, ui.sampleName],
  );
  const readMap = useMapSync(api, owner);
  // What the run would use: the backend's resolution, the tab's values until it answers.
  const measurement = resolved?.settings.measurement ?? overrides;

  // M marks the moment, as in the PySide6 app — unless the operator is typing.
  useEffect(() => {
    if (!thisModeRunning) return;
    const onKey = (e: KeyboardEvent) => {
      const targetTag = (e.target as HTMLElement | null)?.tagName ?? null;
      const { key, metaKey, ctrlKey, altKey, repeat } = e;
      if (isMarkKey({ key, metaKey, ctrlKey, altKey, repeat, targetTag })) void send("mark", () => api.mark());
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [api, send, thisModeRunning]);

  // The backend refuses a spot with a tip off the sample; the same test here
  // saves the round trip. How much a spot near an edge costs is the backend's.
  const spotPreflight = owner ? preflightFor(measurement, pendingSpot) : null;
  const spotOffSample = spotPreflight?.state === "off";

  const spotBlockers: Blocker[] = [];
  if (spotOffSample) spotBlockers.push({ text: `The spot is off the sample: ${describeClearance(spotPreflight!)}. Move it or clear its position.` });
  if (mapError !== null && activeMapId(spots, owner) !== null) spotBlockers.push({ text: mapUnread(mapError), retry: readMap });
  const blockers = run.blockers(spotBlockers);
  const canStart = blockers.length === 0 && !waiting("start");
  // A four-point run is a spot of a map, and says which.
  const start = () => run.start(owner ? async () => ({ spot: await prepareSpot(api, owner) }) : undefined);

  const maxRate = typeof resolved?.derived.max_rate_hz === "number" ? resolved.derived.max_rate_hz : null;
  // The achievable rate is stated once: in the warning when the rate
  // exceeds it, as a quiet line under the timing fields otherwise.
  const rateBanner = !locked && (resolved?.warnings ?? []).some((w) => w.keys.includes("sampling_rate"));
  // The finder's choice replaces the probe current in the form while its run goes.
  const selectedCurrent = selectedSourceCurrent(session, mode);
  const panelValues = selectedCurrent === null || run.panel.values === null ? run.panel.values : { ...run.panel.values, fpp_current: selectedCurrent };

  return (
    <div className={styles.view}>
      <div className={styles.workspace}>
        <header className={styles.controls}>
          <div className={styles.title}>
            <h1 title={MODE_LABEL[mode]}>{MODE_LABEL[mode]}</h1>
            <RunStateBadge mode={mode} />
          </div>
          <div className={styles.buttons}>
            {!thisModeRunning ? (
              <Button variant="primary" size="lg" disabled={!canStart} onClick={() => void start()}>
                <Icons.play /> Start
              </Button>
            ) : (
              <>
                {session.status?.state === "paused" ? (
                  <Button size="lg" disabled={waiting("resume")} onClick={() => void send("resume", () => api.resume())}>
                    <Icons.play /> Resume
                  </Button>
                ) : (
                  <Button size="lg" disabled={waiting("pause")} onClick={() => void send("pause", () => api.pause())}>
                    <Icons.pause /> Pause
                  </Button>
                )}
                <Button size="lg" onClick={() => void send("mark", () => api.mark())} title="Mark this moment in the data (M)">
                  <Icons.flag /> Mark
                </Button>
              </>
            )}
          </div>
        </header>

        <AgentRunNotice mode={mode} />
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <RunOutcome mode={mode} />
        {mode === "four_point" && spotWarning?.refused ? <Notice tone="danger">{spotWarning.message} Nothing was measured.</Notice> : null}
        {thisModeRunning ? null : <StartBlockers blockers={blockers} />}
        {locked ? null : <HazardNotice hazard={resolved?.hazard} />}
        {locked ? null : <Warnings mode={mode} resolved={resolved} />}

        <Readout mode={mode} stale={!thisModeRunning ? "final" : contactOf(session) === "live" ? null : "not live"} />

        <Panel
          className={styles.plotPanel}
          bodyClassName={styles.plotBody}
          title="Live"
          actions={
            <>
              {/* The stream lost part of this run; the backend's file did not. */}
              {session.gap && session.status?.mode === mode ? <Badge tone="warn">Plot partial — file is complete</Badge> : null}
              <ThinnedBadge mode={mode} />
              <div className={own.windowPicker} role="group" aria-label="Time window">
                {WINDOWS.map((w) => (
                  <button
                    key={w.seconds}
                    type="button"
                    data-active={w.seconds === windowS}
                    onClick={() => setWindowS(w.seconds)}
                  >
                    {w.label}
                  </button>
                ))}
              </div>
            </>
          }
        >
          <LivePlot mode={mode} windowS={windowS} />
        </Panel>

        {mode === "four_point" ? (
          <>
            <FourPointPanel running={thisModeRunning} owner={owner} edgeWarnPct={numberSetting(measurement, "fpp_edge_warn_pct", 1)} />
            <MapPanel owner={owner} measurement={measurement} running={thisModeRunning} start={{ enabled: canStart, run: () => void start() }} />
          </>
        ) : null}
      </div>

      <SettingsPanel mode={mode} run={run} values={panelValues} issues={run.panel.issues}>
        {maxRate !== null && !rateBanner && !thisModeRunning ? (
          <div className={styles.derived}>
            Max rate with these settings: <span className="num">{maxRate.toFixed(1)} Hz</span>
          </div>
        ) : null}
      </SettingsPanel>
    </div>
  );
}

function numberSetting(settings: Record<string, unknown>, key: string, fallback: number): number {
  const value = settings[key];
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

/** Shown once the series store has thinned the older part of a long run. */
function ThinnedBadge({ mode }: { mode: Mode }) {
  const sample = useLatestSample();
  if (!sample || sample.mode !== mode || !sample.thinned) return null;
  return (
    <span title="Older samples are drawn as their minimum and maximum; the newest are drawn in full. The file has every sample.">
      <Badge>Older history: min/max</Badge>
    </span>
  );
}

/** `stale`: why what is shown is not what the instrument reads now -- the run
 *  is over, or nothing has arrived since contact was lost. Dimmed and tagged. */
function Readout({ mode, stale: why }: { mode: ContinuousMode; stale: "final" | "not live" | null }) {
  const sample = useLatestSample();
  // Another mode's samples are not this view's numbers.
  const latest = sample && sample.mode === mode ? sample : null;
  const stale = latest === null ? null : why;
  const specs = READOUTS[mode];
  const derived = mode === "four_point" ? latest?.derived : null;
  return (
    <div className={own.readout} data-final={stale !== null || undefined}>
      {specs.map((spec) => {
        const raw = latest?.values[spec.key];
        const value = typeof raw === "number" ? raw : NaN;
        return (
          <div key={spec.key} className={own.readoutCell} data-primary={spec.primary}>
            <span className={own.readoutLabel} style={{ color: spec.color }}>
              {spec.label}
            </span>
            <span className={`${own.readoutValue} num`}>{formatEngineering(value, spec.unit, spec.primary ? 5 : 4)}</span>
          </div>
        );
      })}
      {derived ? (
        <>
          <DerivedCell label="Rs" value={derived.rs} unit="Ω/sq" />
          <DerivedCell label="ρ" value={derived.rho} unit="Ω·cm" />
          <DerivedCell label="σ" value={derived.sigma} unit="S/cm" />
        </>
      ) : null}
      {latest && latest.compliance !== "OK" ? (
        <div className={own.readoutCell}>
          <Badge tone="danger">{latest.compliance === "V_COMP" ? "Voltage compliance" : "Current compliance"}</Badge>
        </div>
      ) : null}
      {stale ? (
        <div className={own.readoutFinal}>
          <Badge tone={stale === "final" ? undefined : "warn"}>{stale}</Badge>
        </div>
      ) : null}
    </div>
  );
}

function DerivedCell({ label, value, unit }: { label: string; value: unknown; unit: string }) {
  const n = typeof value === "number" ? value : NaN;
  return (
    <div className={own.readoutCell}>
      <span className={own.readoutLabel} style={{ color: "var(--data-derived)" }}>
        {label}
      </span>
      <span className={`${own.readoutValue} num`}>{formatEngineering(n, unit)}</span>
    </div>
  );
}
