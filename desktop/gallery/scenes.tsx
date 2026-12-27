import { useState, type ComponentType, type ReactNode } from "react";
import {
  AskedStrip,
  Caption,
  Display,
  Drawing,
  edgeOf,
  Failed,
  Frame,
  HazardPrompt,
  LostContact,
  PlotBar,
  Rail,
  Reported,
  ResultCard,
  RunBar,
  SettingsStrip,
  TodaysSamples,
  Work,
  type Fact,
  type Output,
  type StartReason,
} from "../src/frame";
import { Dialog, Drawer, Key, Readout, Segmented, Stat, Stats } from "../src/ui";
import { ASKED, FILE, IDLE_FACTS, LAST_REPORTED, MIXED, RAIL, RAIL_FOOT, REPORTED, runFacts, STATS, WAFERS } from "./data";
import { MoreFields, StripFields } from "./fields";
import { Parts } from "./Parts";
import { askedPlane, plane, trace } from "./drawings";

const nothing = () => undefined;

/** On to another scene, in the same theme. */
const go = (scene: string) => () => {
  const hash = new URLSearchParams(window.location.hash.slice(1));
  hash.set("scene", scene);
  window.location.hash = hash.toString();
};
const toFirstField = () => document.querySelector<HTMLInputElement>("form input")?.focus();

const OFF: Output = { state: "off", readBack: "14:31:52" };
const ON = { state: "on", volts: "102.4 mV", limit: "5 V" } as const;
const ELAPSED: Fact = { label: "Elapsed", value: "4:11" };
const OHMS = { value: 102.4081, u: 0.0614 };

const LAMP = { off: "lamp-off", on: "lamp-on", hazard: "lamp-hazard", lost: "lamp-unknown", unknown: "lamp-off" };

interface ScreenProps {
  output: Output;
  facts: readonly Fact[];
  mode?: string;
  pane?: ReactNode;
  strip?: ReactNode;
  drawer?: ReactNode;
  over?: ReactNode;
  /** A question is open: a run is going with its output off. */
  asking?: boolean;
  stopFailed?: string;
  children: ReactNode;
}

/** The frame around a scene, as a view would put it together. */
function Screen({ output, facts, mode = "resistance", pane, strip, drawer, over, asking = false, stopFailed, children }: ScreenProps) {
  const [at, setAt] = useState(mode);
  const running = asking || output.state === "on" || (output.state === "unknown" && output.mayBeOn);
  const going = output.state === "on";
  return (
    <Frame
      rail={
        <Rail
          groups={RAIL}
          foot={RAIL_FOOT}
          current={at}
          live={running ? mode : null}
          onGo={setAt}
          operator={{ name: "Ana", onChange: running ? undefined : nothing }}
        />
      }
      bar={
        <RunBar
          output={output}
          drawLamp={plane(LAMP[edgeOf(output)])}
          facts={facts}
          running={running}
          stopFailed={stopFailed}
          onStop={nothing}
          pause={going ? { paused: output.phase === "paused", onToggle: nothing } : undefined}
          onMark={going ? nothing : undefined}
        />
      }
      over={over}
    >
      <Work strip={strip} drawer={drawer}>
        <Display edge={edgeOf(output)} pane={pane} flush={asking}>
          {children}
        </Display>
      </Work>
    </Frame>
  );
}

function Ready({ start, samples = WAFERS }: { start?: ReactNode; samples?: typeof WAFERS }) {
  return (
    <Screen
      output={OFF}
      facts={IDLE_FACTS}
      pane={<TodaysSamples title="Resistance" unit="Ω" quantity="r" samples={samples} onOpen={nothing} />}
      strip={start ?? <Settings />}
    >
      <Drawing draw={plane("ready")} />
    </Screen>
  );
}

function Settings({ sample, after, reasons = [] }: { sample?: string; after?: string; reasons?: StartReason[] }) {
  const [more, setMore] = useState(false);
  return (
    <SettingsStrip reasons={reasons} onStart={go("running")} more={<MoreFields />} moreOpen={more} onMore={() => setMore(!more)}>
      <StripFields sample={sample} after={after} />
    </SettingsStrip>
  );
}

const AT_1_MA = [
  { label: "Voltage", value: "102.445 mV", note: "± 0.051" },
  { label: "Current", value: "1.00000 mA", note: "± 0.00040" },
];
const AT_60_V = [
  { label: "Voltage", value: "60.000 V", note: "± 0.030" },
  { label: "Current", value: "12.527 µA", note: "± 0.016" },
];

function RunPane({ lost = false, wrong = false, show = "running" }: { lost?: boolean; wrong?: boolean; show?: string }) {
  const items = lost ? LAST_REPORTED : wrong ? [...REPORTED.slice(0, 2), { text: "Asked 4-wire, reports 2-wire", state: "wrong" as const }, ...REPORTED.slice(3)] : REPORTED;
  return (
    <>
      <Drawing draw={plane(show)} />
      <Stats split>
        {(show === "running-hazard" ? AT_60_V : AT_1_MA).map((stat) => (
          <Stat key={stat.label} {...stat} />
        ))}
      </Stats>
      <Reported when={lost ? "with the last reading" : "with reading 1 260"} items={items} />
    </>
  );
}

function Trace({ quantity = "r" }: { quantity?: "r" | "v" | "i" }) {
  const [window, setWindow] = useState("5 min");
  return (
    <>
      <PlotBar>
        <Segmented
          look="quiet"
          label="Time shown"
          options={["30 s", "5 min", "1 h", "All"].map((label) => ({ value: label, label }))}
          value={window}
          onChange={setWindow}
        />
      </PlotBar>
      <Drawing draw={trace(quantity)} />
    </>
  );
}

interface RunningProps {
  phase?: "paused" | "stopping";
  drawer?: ReactNode;
  over?: ReactNode;
  logOpen?: boolean;
  onLog?: () => void;
}

function Running({ phase, drawer, over, logOpen, onLog = nothing }: RunningProps) {
  return (
    <Screen
      output={{ ...ON, phase }}
      facts={runFacts(ELAPSED)}
      pane={<RunPane />}
      strip={<AskedStrip asked={ASKED} file={FILE} logOpen={logOpen} onLog={onLog} />}
      drawer={drawer}
      over={over}
    >
      <Caption title="Resistance" note={phase === "paused" ? "last reading before the pause" : "reading 1 260"} />
      <Readout reading={OHMS} unit="Ω" />
      <Stats>
        <Stat label="Mean" value="102.539 Ω" />
        {STATS.map((stat) => (
          <Stat key={stat.label} {...stat} />
        ))}
      </Stats>
      <Trace />
    </Screen>
  );
}

function AboveThreshold() {
  return (
    <Screen
      mode="source_v"
      output={{ state: "on", volts: "60.0 V", limit: "1 mA", above: "30 V" }}
      facts={[{ label: "Voltage source", value: "PVDF film 7" }, { label: "Elapsed", value: "2:11" }]}
      pane={<RunPane show="running-hazard" />}
      strip={<AskedStrip asked={["60 V", "limit 1 mA", "2-wire", "10 Hz"]} file="1798351390_PVDF_film_7_VSRC_60V.csv" onLog={nothing} />}
    >
      <Caption title="Current" note="reading 655" />
      <Readout reading={{ value: 12.5293e-6, u: 0.0158e-6 }} unit="A" />
      <Stats>
        <Stat label="Mean" value="12.64 µA" />
        <Stat label="SD" value="100 nA" note="0.79 %" />
        <Stat label="Readings" value="655" />
      </Stats>
      <Trace quantity="i" />
    </Screen>
  );
}

function Prompt() {
  const [silence, setSilence] = useState("ask");
  return (
    <Screen
      mode="source_v"
      output={OFF}
      facts={[{ label: "Waiting for an answer", value: "PVDF film 7" }, { label: "Operator", value: "Ana", minor: true }]}
      strip={<AskedStrip asked={["60 V", "limit 1 mA", "2-wire", "10 Hz", "until stopped"]} />}
      asking
    >
      <HazardPrompt
        volts="60 V"
        sample="PVDF film 7"
        output="Output is off."
        bounds="Limit 1 mA, up to 60 mW."
        reason="60 V is above the 30 V touch threshold."
        asker="an agent, for Ana"
        draw={askedPlane}
        silence={
          <Segmented
            look="quiet"
            label="Next time"
            options={[
              { value: "ask", label: "Ask every time" },
              { value: "week", label: "Not for 7 days" },
            ]}
            value={silence}
            onChange={setSilence}
          />
        }
        onCancel={go("ready")}
        onConfirm={go("above-threshold")}
      />
    </Screen>
  );
}

function Lost() {
  return (
    <Screen
      output={{ state: "unknown", detail: "was on 0:14 ago", mayBeOn: true }}
      facts={runFacts(ELAPSED)}
      stopFailed="The backend is not answering."
      pane={<RunPane lost show="lost" />}
      strip={<AskedStrip asked={ASKED} file={FILE} onLog={nothing} />}
    >
      <Caption title="Resistance" note="last reading, 0:14 ago" />
      <Readout reading={OHMS} unit="Ω" state="lost" />
      <LostContact at="4:11" kept="1 260 readings are in the file." trying="Trying again every 2 s." onSeenOff={nothing} />
      <Trace />
    </Screen>
  );
}

function Mismatched() {
  return (
    <Screen output={OFF} facts={runFacts({ label: "Ran for", value: "0:02" })} pane={<RunPane wrong show="stopped" />} strip={<Settings />}>
      <Caption title="Resistance" note="not a 4-wire value" />
      <Readout reading={{ value: 102.999, u: 0.062 }} unit="Ω" state="past" />
      <Failed
        what="Stopped: the instrument reports 2-wire"
        check="This run asked for 4-wire. The voltage was read at the force leads, so lead and contact resistance is in the number."
        kept="Output is off. 3 rows are in the file."
        again={{ label: "Start wafer A3 again", onStart: nothing }}
        onSeen={nothing}
      />
      <Trace />
    </Screen>
  );
}

function FailedRun() {
  return (
    <Screen output={{ state: "unknown", detail: "not read yet", mayBeOn: false }} facts={IDLE_FACTS} strip={<Settings />} pane={<TodaysSamples title="Resistance" unit="Ω" quantity="r" samples={[]} />}>
      <Caption title="Resistance" note="wafer A3" />
      <Readout reading={{ value: null }} unit="Ω" state="past" />
      <Failed what="No answer from GPIB 24" check="Check the cable and that the instrument is on." kept="Nothing was measured, and no file was made." onSeen={nothing} />
    </Screen>
  );
}

function Done() {
  return (
    <Screen
      output={{ state: "off", readBack: "14:36:04" }}
      facts={runFacts({ label: "Ran for", value: "4:11" })}
      strip={<Settings sample="wafer A4" after="run-12" />}
      pane={
        <TodaysSamples
          title="Resistance"
          unit="Ω"
          quantity="r"
          current="a3"
          samples={[{ id: "a3", name: "wafer A3", time: "14:36", value: 102.539, u: 0.062 }, ...WAFERS]}
          onOpen={nothing}
        />
      }
    >
      <ResultCard
        title="Resistance"
        note="mean of 1 260 readings, wafer A3"
        reading={{ value: 102.539, u: 0.0622 }}
        unit="Ω"
        stats={STATS}
        file={{ name: FILE, note: "measurement_data/Ana, 1 260 readings. Stopped by Ana after 4:12." }}
        onOpenFolder={nothing}
        onCopy={nothing}
      />
      <Trace />
    </Screen>
  );
}

function OpenDialog() {
  const [open, setOpen] = useState(true);
  const close = () => setOpen(false);
  const settings = (
    <Dialog
      title="Settings"
      width="wide"
      onClose={close}
      actions={
        <>
          <Key onClick={close}>Discard</Key>
          <Key kind="primary">Save</Key>
        </>
      }
    >
      <div className="fields">
        <StripFields />
      </div>
    </Dialog>
  );
  return <Running onLog={() => setOpen(true)} over={open ? settings : null} />;
}

function Question() {
  return (
    <Running
      over={
        <Dialog
          title="Use 100 µA?"
          actions={
            <>
              <Key>Abort</Key>
              <Key kind="primary">Proceed</Key>
            </>
          }
        >
          <p>At 1 mA the four-point voltage would pass the limit. Output is off.</p>
        </Dialog>
      }
    />
  );
}

/** A question that came while Settings was open; Abort closes Settings. */
function Stacked() {
  const [below, setBelow] = useState(true);
  return (
    <Running
      over={
        <>
          {below ? (
            <Dialog title="Settings" width="wide" onClose={nothing}>
              <StripFields />
            </Dialog>
          ) : null}
          <Dialog title="Use 100 µA?" actions={<Key onClick={() => setBelow(false)}>Abort</Key>}>
            <p>At 1 mA the four-point voltage would pass the limit. Output is off.</p>
          </Dialog>
        </>
      }
    />
  );
}

function OpenDrawer() {
  const [open, setOpen] = useState(true);
  const log = (
    <Drawer title="Log" onClose={() => setOpen(false)}>
      <p>14:31:55 Output on, 1 mA</p>
      <p>14:34:46 Mark: lamp on</p>
    </Drawer>
  );
  return <Running logOpen={open} onLog={() => setOpen(!open)} drawer={open ? log : null} />;
}

export const SCENES: Record<string, ComponentType> = {
  parts: Parts,
  ready: () => <Ready />,
  "ready-decades": () => <Ready samples={MIXED} />,
  "start-off": () => (
    <Ready start={<Settings sample="" reasons={[{ text: "Name the sample.", onGo: toFirstField }, { text: "Voltage limit: above 60 V" }]} />} />
  ),
  running: () => <Running />,
  paused: () => <Running phase="paused" />,
  "above-threshold": AboveThreshold,
  prompt: Prompt,
  lost: Lost,
  mismatch: Mismatched,
  failed: FailedRun,
  done: Done,
  dialog: OpenDialog,
  question: Question,
  stacked: Stacked,
  drawer: OpenDrawer,
};
