// The views, in the order the rail shows them. A new view is one entry here; a
// new test is none: it is its mode's view, and comes from the backend.

import type { ComponentType } from "react";
import { MODE_LABEL } from "../lib/fields";
import type { RailEntry } from "../frame";
import { movementOf, railTests } from "../lib/namedTest";
import type { TestsState } from "../state/tests";
import type { View } from "../state/ui";
import type { TimedMode } from "../lib/continuous/reading";
import { ContinuousView } from "./continuous/ContinuousView";
import { FourPointView } from "./fourPoint/FourPointView";
import { ResultsView } from "./results/ResultsView";
import { SettingsView } from "./settings/SettingsView";
import { modeScreen } from "./shared/ModeScreen";
import { SweepView } from "./sweep/SweepView";
import { Stage } from "./shared/Stage";
import { TestList } from "./tests/TestList";
import { TestView } from "./tests/TestView";
import { VdpView } from "./vdp/VdpView";

/** The modes set by hand, and what is not a measurement. */
export type ViewGroup = "manual" | "review";

export interface ViewEntry extends RailEntry<View> {
  group: ViewGroup;
  /** Draws itself on a Stage. */
  component: ComponentType;
}

/** One component per mode, so that nothing of one is carried to another. */
const continuous = (mode: TimedMode): ComponentType => modeScreen(mode, () => <ContinuousView mode={mode} />);

export const VIEWS: readonly ViewEntry[] = [
  { id: "resistance", label: MODE_LABEL.resistance, group: "manual", icon: "resistance", component: continuous("resistance") },
  { id: "source_v", label: MODE_LABEL.source_v, group: "manual", icon: "source_v", component: continuous("source_v") },
  { id: "source_i", label: MODE_LABEL.source_i, group: "manual", icon: "source_i", component: continuous("source_i") },
  { id: "four_point", label: MODE_LABEL.four_point, group: "manual", icon: "four_point", component: modeScreen("four_point", FourPointView) },
  { id: "sweep", label: MODE_LABEL.sweep, group: "manual", icon: "sweep", component: modeScreen("sweep", SweepView) },
  { id: "vdp", label: MODE_LABEL.vdp, group: "manual", icon: "vdp", component: modeScreen("vdp", VdpView) },
  { id: "results", label: "Results", group: "review", icon: "results", component: ResultsView },
  { id: "settings", label: "Settings", group: "review", icon: "settings", component: SettingsView },
];

const NamedTest = () => <TestView screenOf={componentOf} />;
const AllTests = () => (
  <Stage>
    <TestList />
  </Stage>
);

/** What draws a view; the first one for a view that is no longer there. */
export function componentOf(view: View): ComponentType {
  if (view.startsWith("test:")) return NamedTest;
  if (view === "tests") return AllTests;
  return (VIEWS.find(({ id }) => id === view) ?? VIEWS[0]!).component;
}

/** The tests in the rail. `keep`: the views that must be among them. */
export function testEntries({ list, opened }: TestsState, keep: readonly (View | null)[]): RailEntry<View>[] {
  if (list === null) return [];
  const { entries, more } = railTests(list.tests, opened, keep.flatMap((view) => (view?.startsWith("test:") ? [view.slice(5)] : [])));
  const saved = list.tests.some(({ scope }) => scope !== "built-in") || list.unreadable.length > 0;
  return [
    ...entries.map(({ definition }): RailEntry<View> => ({ id: `test:${definition.id}`, label: definition.title, icon: movementOf(definition) })),
    ...(saved ? [{ id: "tests" as const, label: more > 0 ? `All tests, ${more} more` : "All tests", icon: "tests" as const }] : []),
  ];
}
