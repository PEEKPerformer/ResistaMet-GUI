// The views, in the order the rail shows them. A new view is one entry here.

import type { ComponentType } from "react";
import type { IconName } from "../components/icons";
import { MODE_LABEL } from "../lib/fields";
import type { View } from "../state/ui";
import { ContinuousView, type ContinuousMode } from "./continuous/ContinuousView";
import { ResultsView } from "./results/ResultsView";
import { SweepView } from "./sweep/SweepView";
import { VdpView } from "./vdp/VdpView";

export interface ViewEntry {
  id: View;
  label: string;
  icon: IconName;
  section: "Measure" | "Review";
  component: ComponentType;
}

/** One component per continuous mode, so switching modes remounts the plot
 *  with the right traces. */
function continuous(mode: ContinuousMode): ComponentType {
  return function ContinuousModeView() {
    return <ContinuousView mode={mode} />;
  };
}

export const VIEWS: readonly ViewEntry[] = [
  { id: "resistance", label: MODE_LABEL.resistance, icon: "resistance", section: "Measure", component: continuous("resistance") },
  { id: "source_v", label: MODE_LABEL.source_v, icon: "voltage", section: "Measure", component: continuous("source_v") },
  { id: "source_i", label: MODE_LABEL.source_i, icon: "current", section: "Measure", component: continuous("source_i") },
  { id: "four_point", label: MODE_LABEL.four_point, icon: "fourPoint", section: "Measure", component: continuous("four_point") },
  { id: "sweep", label: MODE_LABEL.sweep, icon: "sweep", section: "Measure", component: SweepView },
  { id: "vdp", label: MODE_LABEL.vdp, icon: "vdp", section: "Measure", component: VdpView },
  { id: "results", label: "Results", icon: "results", section: "Review", component: ResultsView },
];
