// The views, in the order the rail shows them. A new view is one entry here.

import type { ComponentType } from "react";
import type { Movement } from "../instrument/plane/Plane";
import { MODE_LABEL } from "../lib/fields";
import type { View } from "../state/ui";
import type { TimedMode } from "../lib/continuous/reading";
import { ContinuousView } from "./continuous/ContinuousView";
import { OldFourPoint } from "./continuous/OldFourPoint";
import { ResultsView } from "./results/ResultsView";
import { SettingsView } from "./settings/SettingsView";
import { SweepView } from "./sweep/SweepView";
import { VdpView } from "./vdp/VdpView";

/** Named tests, the modes set by hand, and what is not a measurement. */
export type ViewGroup = "tests" | "manual" | "review";

export interface ViewEntry {
  id: View;
  label: string;
  group: ViewGroup;
  icon: Movement;
  /** Draws itself on a Stage. */
  component: ComponentType;
}

/** One component per mode, so that nothing of one is carried to another. */
function continuous(mode: TimedMode): ComponentType {
  return function ContinuousModeView() {
    return <ContinuousView mode={mode} />;
  };
}

export const VIEWS: readonly ViewEntry[] = [
  { id: "resistance", label: MODE_LABEL.resistance, group: "manual", icon: "resistance", component: continuous("resistance") },
  { id: "source_v", label: MODE_LABEL.source_v, group: "manual", icon: "source_v", component: continuous("source_v") },
  { id: "source_i", label: MODE_LABEL.source_i, group: "manual", icon: "source_i", component: continuous("source_i") },
  { id: "four_point", label: MODE_LABEL.four_point, group: "manual", icon: "four_point", component: () => <OldFourPoint mode="four_point" /> },
  { id: "sweep", label: MODE_LABEL.sweep, group: "manual", icon: "sweep", component: SweepView },
  { id: "vdp", label: MODE_LABEL.vdp, group: "manual", icon: "vdp", component: VdpView },
  { id: "results", label: "Results", group: "review", icon: "results", component: ResultsView },
  { id: "settings", label: "Settings", group: "review", icon: "settings", component: SettingsView },
];
