// The frame around a scene, for every scene there is.

import { useState, type ReactNode } from "react";
import { Display, edgeOf, Frame, Rail, RunBar, Work, type Fact, type Output } from "../src/frame";
import { RAIL, RAIL_FOOT } from "./data";
import { plane } from "./drawings";

const nothing = () => undefined;

const LAMP = { off: "lamp-off", on: "lamp-on", hazard: "lamp-hazard", lost: "lamp-unknown", unknown: "lamp-off", unconnected: "lamp-unconnected" };
const LOG = { open: false, onToggle: nothing };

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
  log?: { open: boolean; onToggle: () => void } | undefined;
  stopFailed?: string;
  children: ReactNode;
}

/** The frame around a scene, as a view would put it together. */
export function Screen(props: ScreenProps) {
  const { output, facts, mode = "resistance", pane, strip, drawer, over, asking = false, log = LOG, stopFailed, children } = props;
  const [at, setAt] = useState(mode);
  const running = asking || output.state === "on" || (output.state === "unknown" && output.mayBeOn);
  const going = output.state === "on";
  return (
    <Frame
      rail={
        <Rail
          groups={RAIL}
          foot={RAIL_FOOT}
          log={log}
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
